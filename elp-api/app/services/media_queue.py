"""媒体任务原子领取、租约恢复、重试与终态保护。"""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import exists, or_, select, text
from sqlalchemy.orm import Session, aliased

from app.core.config import Settings
from app.core.security import utc_now
from app.models.chapter import CourseChapter
from app.models.media_job import MediaJob
from app.models.video import Video

_AI_JOB_TYPES = {"ASR", "SUMMARY", "PREDEFINED_QA", "LEARNING_ASSIST"}


def _backoff(attempt: int) -> timedelta:
    return timedelta(seconds=min(5 * (2 ** max(attempt - 1, 0)), 300))


def recover_expired_leases(db: Session, settings: Settings) -> int:
    now = utc_now()
    rows = db.scalars(
        select(MediaJob)
        .where(MediaJob.status == "RUNNING", MediaJob.available_at <= now)
        .order_by(MediaJob.available_at, MediaJob.created_at)
        .with_for_update(skip_locked=True)
    ).all()
    for job in rows:
        job.last_error = "WORKER_LEASE_EXPIRED"
        if int(job.attempt_count) >= int(job.max_attempts):
            job.status = "FAILED"
            job.finished_at = now
        else:
            job.status = "RETRY_WAIT"
            job.available_at = now + _backoff(int(job.attempt_count))
            job.finished_at = None
        job.updated_at = now
    db.commit()
    return len(rows)


def claim_job(db: Session, settings: Settings) -> MediaJob | None:
    recover_expired_leases(db, settings)
    now = utc_now()
    active_asr = aliased(MediaJob)
    # 转写尚未终态时不让学习辅助反复领取并消耗重试次数；ASR 失败终态后再由辅助任务
    # 对缺失转写执行有界重试。课程级判断不能使用 content_version，因为 ASR 使用视频版本。
    course_videos = (
        select(Video.id)
        .join(CourseChapter, CourseChapter.id == Video.chapter_id)
        .where(CourseChapter.course_id == MediaJob.course_id)
    )
    asr_pending = exists(
        select(1).where(
            active_asr.video_id.in_(course_videos),
            active_asr.type == "ASR",
            active_asr.status.in_(("PENDING", "RUNNING", "RETRY_WAIT")),
        )
    )
    job = db.scalar(
        select(MediaJob)
        .where(
            MediaJob.status.in_(("PENDING", "RETRY_WAIT")),
            MediaJob.available_at <= now,
            or_(MediaJob.type != "LEARNING_ASSIST", ~asr_pending),
        )
        .order_by(MediaJob.available_at, MediaJob.created_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if job is None:
        db.rollback()
        return None
    job.status = "RUNNING"
    job.attempt_count = int(job.attempt_count) + 1
    job.started_at = now
    job.available_at = now + timedelta(seconds=settings.media_job_lease_seconds)
    job.updated_at = now
    db.commit()
    return job


def complete_job(db: Session, job_id: str) -> None:
    # FOR UPDATE 是当前读，避免 REPEATABLE READ 快照或 identity map 返回旧 RUNNING。
    current = db.execute(
        text("SELECT status FROM media_jobs WHERE id = :job_id FOR UPDATE"),
        {"job_id": job_id},
    ).scalar_one_or_none()
    if current != "RUNNING":
        # 取消、租约恢复或终态后的迟到完成必须幂等退出，且不得提交处理器未完成的写入。
        db.rollback()
        return
    now = utc_now()
    db.execute(
        text(
            "UPDATE media_jobs SET status = 'SUCCEEDED', finished_at = :now, updated_at = :now"
            " WHERE id = :job_id AND status = 'RUNNING'"
        ),
        {"job_id": job_id, "now": now},
    )
    db.commit()


def fail_job(db: Session, job_id: str, reason: str, *, permanent: bool = False) -> None:
    job = db.scalar(
        select(MediaJob)
        .where(MediaJob.id == job_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if job is None or job.status != "RUNNING":
        db.rollback()
        return
    now = utc_now()
    job.last_error = reason[:2000]
    job.updated_at = now
    if permanent or int(job.attempt_count) >= int(job.max_attempts):
        job.status = "FAILED"
        job.finished_at = now
    else:
        job.status = "RETRY_WAIT"
        job.available_at = now + _backoff(int(job.attempt_count))
        job.finished_at = None
    db.commit()


def cancel_job(db: Session, job_id: str) -> None:
    current = db.execute(
        text("SELECT status FROM media_jobs WHERE id = :job_id FOR UPDATE"),
        {"job_id": job_id},
    ).scalar_one_or_none()
    if current not in {"PENDING", "RUNNING", "RETRY_WAIT"}:
        db.rollback()
        return
    now = utc_now()
    db.execute(
        text(
            "UPDATE media_jobs SET status = 'CANCELLED', started_at = COALESCE(started_at, :now),"
            " finished_at = :now, updated_at = :now WHERE id = :job_id"
            " AND status IN ('PENDING', 'RUNNING', 'RETRY_WAIT')"
        ),
        {"job_id": job_id, "now": now},
    )
    db.commit()


def lock_ai_job(db: Session, job: MediaJob) -> tuple[bool, bool]:
    """按“课程 -> 任务”顺序加当前读锁，返回 ``(任务仍运行, 课程敏感)``。

    调用方必须保持事务直至 provider/对象写入和任务终态提交完成。课程敏感切换使用
    相同锁顺序，因此切换只能串行发生在本次 AI 处理之前或之后。
    """
    course_id = job.course_id
    if course_id is None and job.video_id is not None:
        course_id = db.execute(
            text(
                "SELECT ch.course_id FROM videos v"
                " JOIN course_chapters ch ON ch.id = v.chapter_id WHERE v.id = :video_id"
            ),
            {"video_id": job.video_id},
        ).scalar_one_or_none()
    sensitivity: str | None = None
    if course_id is not None:
        sensitivity = db.execute(
            text("SELECT sensitivity FROM courses WHERE id = :course_id FOR UPDATE"),
            {"course_id": course_id},
        ).scalar_one_or_none()
    status = db.execute(
        text("SELECT status FROM media_jobs WHERE id = :job_id FOR UPDATE"),
        {"job_id": job.id},
    ).scalar_one_or_none()
    db.expire(job, ["status"])
    return status == "RUNNING", sensitivity == "SENSITIVE"


def is_sensitive_job(db: Session, job: MediaJob) -> bool:
    if job.type not in _AI_JOB_TYPES:
        return False
    row = db.execute(
        text(
            "SELECT c.sensitivity FROM courses c"
            " WHERE c.id = :course_id OR c.id = ("
            "   SELECT ch.course_id FROM videos v JOIN course_chapters ch ON ch.id = v.chapter_id"
            "   WHERE v.id = :video_id)"
        ),
        {"course_id": job.course_id, "video_id": job.video_id},
    ).scalar_one_or_none()
    return row == "SENSITIVE"
