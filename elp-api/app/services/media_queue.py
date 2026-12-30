"""核心媒体任务（VIDEO_METADATA / COVER_EXTRACT）原子领取、租约恢复、重试与终态保护。"""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import utc_now
from app.models.media_job import MediaJob


def _backoff(attempt: int) -> timedelta:
    return timedelta(seconds=min(5 * (2 ** max(attempt - 1, 0)), 300))


def recover_expired_leases(db: Session, settings: Settings) -> int:
    now = utc_now()
    rows = db.scalars(
        select(MediaJob)
        .where(MediaJob.status == "RUNNING", MediaJob.available_at <= func.utc_timestamp(6))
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
    job = db.scalar(
        select(MediaJob)
        .where(
            MediaJob.status.in_(("PENDING", "RETRY_WAIT")),
            MediaJob.available_at <= func.utc_timestamp(6),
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
    job._claim_attempt = int(job.attempt_count)  # type: ignore[attr-defined]
    job.started_at = now
    job.available_at = now + timedelta(seconds=settings.media_job_lease_seconds)
    job.updated_at = now
    db.commit()
    return job


def claimed_attempt(job: MediaJob) -> int:
    token = getattr(job, "_claim_attempt", None)
    if token is not None:
        return int(token)
    return int(job.attempt_count)


def _session_claim_attempt(db: Session, job_id: str) -> int | None:
    for candidate in db.identity_map.values():
        if isinstance(candidate, MediaJob) and candidate.id == job_id:
            token = getattr(candidate, "_claim_attempt", None)
            if token is not None:
                return int(token)
    return None


def _current_job_attempt(db: Session, job_id: str) -> tuple[str | None, int | None, int | None]:
    row = db.execute(
        text(
            "SELECT status, attempt_count, max_attempts FROM media_jobs"
            " WHERE id = :job_id FOR UPDATE"
        ),
        {"job_id": job_id},
    ).one_or_none()
    if row is None:
        return None, None, None
    return str(row[0]), int(row[1]), int(row[2])


def complete_job(
    db: Session,
    job_id: str,
    *,
    attempt_count: int | None = None,
    commit: bool = True,
) -> bool:
    current, current_attempt, _ = _current_job_attempt(db, job_id)
    expected = attempt_count if attempt_count is not None else _session_claim_attempt(db, job_id)
    if current != "RUNNING" or (expected is not None and current_attempt != expected):
        db.rollback()
        return False
    now = utc_now()
    result = db.execute(
        text(
            "UPDATE media_jobs SET status = 'SUCCEEDED', finished_at = :now, updated_at = :now"
            " WHERE id = :job_id AND status = 'RUNNING' AND attempt_count = :attempt_count"
        ),
        {"job_id": job_id, "now": now, "attempt_count": current_attempt},
    )
    changed = getattr(result, "rowcount", 0) == 1
    if changed and commit:
        db.commit()
    elif not changed:
        db.rollback()
    return changed


def fail_job(
    db: Session,
    job_id: str,
    reason: str,
    *,
    permanent: bool = False,
    attempt_count: int | None = None,
    commit: bool = True,
) -> bool:
    current, current_attempt, max_attempts = _current_job_attempt(db, job_id)
    expected = attempt_count if attempt_count is not None else _session_claim_attempt(db, job_id)
    if (
        current != "RUNNING"
        or current_attempt is None
        or max_attempts is None
        or (expected is not None and current_attempt != expected)
    ):
        db.rollback()
        return False
    now = utc_now()
    if permanent or current_attempt >= max_attempts:
        status = "FAILED"
        available_at = now
        finished_at = now
    else:
        status = "RETRY_WAIT"
        available_at = now + _backoff(current_attempt)
        finished_at = None
    result = db.execute(
        text(
            "UPDATE media_jobs SET status = :status, last_error = :reason,"
            " available_at = :available_at, finished_at = :finished_at, updated_at = :now"
            " WHERE id = :job_id AND status = 'RUNNING' AND attempt_count = :attempt_count"
        ),
        {
            "job_id": job_id,
            "status": status,
            "reason": reason[:2000],
            "available_at": available_at,
            "finished_at": finished_at,
            "now": now,
            "attempt_count": current_attempt,
        },
    )
    changed = getattr(result, "rowcount", 0) == 1
    if changed and commit:
        db.commit()
    elif not changed:
        db.rollback()
    return changed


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
