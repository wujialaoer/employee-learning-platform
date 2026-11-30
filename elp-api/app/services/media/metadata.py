"""异步视频元数据处理：流式下载、ffprobe、READY 写入与下游任务。"""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.exc import InvalidRequestError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.media_job import MediaJob
from app.services.media.ffmpeg import MediaMetadataError, download_object, probe_video
from app.services.media_cleanup import schedule_refresh_jobs, write_operation_log
from app.services.media_queue import claimed_attempt, complete_job, fail_job

logger = logging.getLogger(__name__)


def _video_context(db: Session, job: MediaJob) -> tuple[str, str, str, str] | None:
    row = db.execute(
        text(
            "SELECT v.id, v.status, v.object_key, c.id AS course_id FROM videos v"
            " JOIN course_chapters ch ON ch.id = v.chapter_id"
            " JOIN courses c ON c.id = ch.course_id WHERE v.id = :video_id"
        ),
        {"video_id": job.video_id},
    ).first()
    return None if row is None else (str(row[0]), str(row[1]), str(row[2]), str(row[3]))


def _mark_failed(db: Session, video_id: str, reason: str) -> None:
    result = db.execute(
        text(
            "UPDATE videos SET status = 'FAILED', failure_reason = :reason,"
            " version = version + 1 WHERE id = :video_id"
            "   AND status NOT IN ('READY', 'FAILED')"
        ),
        {"video_id": video_id, "reason": reason},
    )
    if getattr(result, "rowcount", 0):
        retained = (
            db.execute(
                text(
                    "SELECT v.object_key, v.size_bytes, c.lecturer_id FROM videos v"
                    " JOIN course_chapters ch ON ch.id = v.chapter_id"
                    " JOIN courses c ON c.id = ch.course_id WHERE v.id = :video_id"
                ),
                {"video_id": video_id},
            )
            .mappings()
            .one()
        )
        write_operation_log(
            db,
            operator_id=str(retained["lecturer_id"]),
            action="VIDEO_FAILED_CLEANUP",
            target_type="video",
            target_id=video_id,
            detail={
                "rawObjectKey": str(retained["object_key"]),
                "rawSizeBytes": int(retained["size_bytes"]),
                "quotaOwnerId": str(retained["lecturer_id"]),
                "retryable": True,
                "storageDeleted": False,
            },
            request_id="worker-video-metadata-failure",
        )


def _fail_metadata_job(
    db: Session,
    job: MediaJob,
    *,
    course_id: str,
    video_id: str,
    reason: str,
    permanent: bool,
) -> None:
    """Lock C→J→V and commit video failure plus job transition atomically."""
    attempt = claimed_attempt(job)
    db.execute(
        text("SELECT id FROM courses WHERE id = :course_id FOR UPDATE"),
        {"course_id": course_id},
    )
    job_row = db.execute(
        text("SELECT status, attempt_count FROM media_jobs WHERE id = :job_id FOR UPDATE"),
        {"job_id": job.id},
    ).one_or_none()
    if job_row is None or str(job_row[0]) != "RUNNING" or int(job_row[1]) != attempt:
        db.rollback()
        return
    video_status = db.execute(
        text("SELECT status FROM videos WHERE id = :video_id FOR UPDATE"),
        {"video_id": video_id},
    ).scalar_one_or_none()
    if video_status is None:
        db.rollback()
        return
    if video_status == "READY":
        complete_job(db, job.id, attempt_count=attempt, commit=False)
        db.commit()
        return
    _mark_failed(db, video_id, reason)
    fail_job(
        db,
        job.id,
        reason,
        permanent=permanent,
        attempt_count=attempt,
        commit=False,
    )
    db.commit()


def process_metadata_job(db: Session, settings: Settings, job: MediaJob) -> None:
    try:
        db.refresh(job)
        attempt = claimed_attempt(job)
        if job.status != "RUNNING" or int(job.attempt_count) != attempt:
            return
    except InvalidRequestError:
        # 任务行在领取后被并发删除（讲师删除视频触发清理），幂等退出而非崩溃。
        db.rollback()
        return
    context = _video_context(db, job)
    if context is None:
        fail_job(db, job.id, "VIDEO_NOT_FOUND", permanent=True, attempt_count=attempt)
        return
    video_id, status, object_key, course_id = context
    if status == "READY":
        schedule_refresh_jobs(db, course_id)
        complete_job(db, job.id, attempt_count=attempt)
        return
    if status != "PROCESSING":
        fail_job(
            db,
            job.id,
            "VIDEO_NOT_PROCESSING",
            permanent=True,
            attempt_count=attempt,
        )
        return

    # 阶段一（无锁）：下载与 ffprobe 是长耗时操作，不得在持有课程行锁时执行。
    metadata = None
    temporary: tempfile.TemporaryDirectory[str] | None = None
    try:
        Path(settings.worker_temp_dir).mkdir(parents=True, exist_ok=True)
        temporary = tempfile.TemporaryDirectory(
            dir=settings.worker_temp_dir, prefix=f"metadata-{job.id}-"
        )
        source = Path(temporary.name) / "input.mp4"
        download_object(settings, key=object_key, destination=source)
        metadata = probe_video(source)
    except Exception as exc:
        logger.exception("video_metadata_failed", extra={"videoId": video_id, "jobId": job.id})
        db.rollback()
        reason = str(exc) if isinstance(exc, MediaMetadataError) else "MEDIA_PROCESSING_FAILED"
        _fail_metadata_job(
            db,
            job,
            course_id=course_id,
            video_id=video_id,
            reason=reason,
            permanent=isinstance(exc, MediaMetadataError),
        )
        return
    finally:
        if temporary is not None:
            temporary.cleanup()

    # 阶段二（短持锁）：锁序统一为 C→job→V，与 cleanup_video/schedule_refresh_jobs
    # 及 complete_upload 保持一致，避免与课程/视频管理路径互相等待成环（D-045 #3）。
    try:
        db.execute(
            text("SELECT id FROM courses WHERE id = :course_id FOR UPDATE"),
            {"course_id": course_id},
        )
        locked_job = db.execute(
            text("SELECT status, attempt_count FROM media_jobs WHERE id = :job_id FOR UPDATE"),
            {"job_id": job.id},
        ).one_or_none()
        if locked_job is None or str(locked_job[0]) != "RUNNING" or int(locked_job[1]) != attempt:
            db.rollback()
            return
        video_status = db.execute(
            text("SELECT status FROM videos WHERE id = :video_id FOR UPDATE"),
            {"video_id": video_id},
        ).scalar_one_or_none()
        if video_status != "PROCESSING":
            db.rollback()
            return
        db.execute(
            text(
                "UPDATE videos SET status = 'READY', duration_sec = :duration,"
                " width = :width, height = :height, failure_reason = NULL,"
                " version = version + 1 WHERE id = :video_id AND status = 'PROCESSING'"
            ),
            {
                "video_id": video_id,
                "duration": metadata.durationSec,
                "width": metadata.width,
                "height": metadata.height,
            },
        )
        schedule_refresh_jobs(db, course_id)
        complete_job(db, job.id, attempt_count=attempt)
    except Exception:
        logger.exception(
            "video_metadata_commit_failed", extra={"videoId": video_id, "jobId": job.id}
        )
        db.rollback()
        _fail_metadata_job(
            db,
            job,
            course_id=course_id,
            video_id=video_id,
            reason="MEDIA_COMMIT_FAILED",
            permanent=False,
        )
