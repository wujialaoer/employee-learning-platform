"""P0-08A 媒体队列、租约、重试、终态与敏感课程测试。"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.security import utc_now
from app.models.media_job import MediaJob
from app.services.media_queue import (
    cancel_job,
    claim_job,
    complete_job,
    fail_job,
    is_sensitive_job,
    lock_ai_job,
    recover_expired_leases,
)
from tests.test_courses_support import (
    LECTURER_A,
    isolated_database,
    isolated_engine,
    seed_category,
    seed_course,
    seed_media_job,
    user_id_of,
)


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    with isolated_engine() as instance:
        yield instance


@pytest.fixture
def database(engine: Engine) -> Iterator[sessionmaker[Session]]:
    with isolated_database(engine) as factory:
        yield factory


@pytest.fixture
def db(database: sessionmaker[Session]) -> Iterator[Session]:
    with database() as session:
        yield session


@pytest.fixture
def settings() -> Settings:
    return Settings(app_env="test", media_job_lease_seconds=60)


def seed_course_with_video(db: Session, *, sensitivity: str = "NORMAL") -> dict[str, str]:
    seeded = seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=seed_category(db),
        sensitivity=sensitivity,
        with_curriculum=True,
    )
    return {"courseId": seeded["courseId"], "videoId": seeded["videoId"]}


def test_claim_is_atomic_and_completed_job_is_not_reclaimed(
    db: Session, settings: Settings
) -> None:
    seeded = seed_course_with_video(db)
    job_id = seed_media_job(
        db,
        course_id=seeded["courseId"],
        job_type="VIDEO_METADATA",
        video_id=seeded["videoId"],
    )

    first = claim_job(db, settings)
    second = claim_job(db, settings)
    assert first is not None and first.id == job_id
    assert first.status == "RUNNING"
    assert first.attempt_count == 1
    assert second is None

    complete_job(db, job_id)
    assert claim_job(db, settings) is None
    complete_job(db, job_id)
    assert (
        db.execute(
            text("SELECT status FROM media_jobs WHERE id = :job_id"), {"job_id": job_id}
        ).scalar_one()
        == "SUCCEEDED"
    )


def test_retry_uses_backoff_and_permanent_failure_is_terminal(
    db: Session, settings: Settings
) -> None:
    seeded = seed_course_with_video(db)
    job_id = seed_media_job(
        db,
        course_id=seeded["courseId"],
        job_type="VIDEO_METADATA",
        video_id=seeded["videoId"],
    )
    claim_job(db, settings)
    fail_job(db, job_id, "temporary")
    row = db.execute(
        text("SELECT status, attempt_count, available_at FROM media_jobs WHERE id = :job_id"),
        {"job_id": job_id},
    ).one()
    assert row[0] == "RETRY_WAIT"
    assert row[1] == 1
    assert row[2] > utc_now()

    db.execute(
        text("UPDATE media_jobs SET available_at = :now WHERE id = :job_id"),
        {"job_id": job_id, "now": utc_now() - timedelta(seconds=1)},
    )
    db.commit()
    second = claim_job(db, settings)
    assert second is not None and second.attempt_count == 2
    fail_job(db, job_id, "permanent", permanent=True)
    assert claim_job(db, settings) is None
    fail_job(db, job_id, "again", permanent=True)
    assert (
        db.execute(
            text("SELECT status FROM media_jobs WHERE id = :job_id"), {"job_id": job_id}
        ).scalar_one()
        == "FAILED"
    )


def test_expired_lease_is_recovered(db: Session, settings: Settings) -> None:
    seeded = seed_course_with_video(db)
    job_id = seed_media_job(
        db,
        course_id=seeded["courseId"],
        job_type="VIDEO_METADATA",
        video_id=seeded["videoId"],
    )
    claim_job(db, settings)
    db.execute(
        text("UPDATE media_jobs SET available_at = :now WHERE id = :job_id"),
        {"job_id": job_id, "now": utc_now() - timedelta(seconds=1)},
    )
    db.commit()

    assert recover_expired_leases(db, settings) == 1
    row = db.execute(
        text("SELECT status, last_error FROM media_jobs WHERE id = :job_id"),
        {"job_id": job_id},
    ).one()
    assert row[0] == "RETRY_WAIT"
    assert row[1] == "WORKER_LEASE_EXPIRED"


def test_terminal_status_cannot_be_resurrected(db: Session, settings: Settings) -> None:
    seeded = seed_course_with_video(db)
    job_id = seed_media_job(
        db,
        course_id=seeded["courseId"],
        job_type="VIDEO_METADATA",
        video_id=seeded["videoId"],
    )
    cancel_job(db, job_id)
    with pytest.raises(DBAPIError):
        db.execute(
            text("UPDATE media_jobs SET status = 'PENDING' WHERE id = :job_id"),
            {"job_id": job_id},
        )
        db.commit()


def test_sensitive_course_blocks_ai_job_before_execution(db: Session) -> None:
    sensitive = seed_course_with_video(db, sensitivity="SENSITIVE")
    job = MediaJob(type="ASR", course_id=None, video_id=sensitive["videoId"])
    assert is_sensitive_job(db, job) is True


def test_cancelled_job_ignores_late_complete_and_fail(db: Session, settings: Settings) -> None:
    seeded = seed_course_with_video(db)
    job_id = seed_media_job(
        db,
        course_id=seeded["courseId"],
        job_type="VIDEO_METADATA",
        video_id=seeded["videoId"],
    )
    claim_job(db, settings)
    cancel_job(db, job_id)
    cancel_job(db, job_id)
    complete_job(db, job_id)
    fail_job(db, job_id, "late", permanent=True)
    assert (
        db.execute(
            text("SELECT status FROM media_jobs WHERE id = :job_id"), {"job_id": job_id}
        ).scalar_one()
        == "CANCELLED"
    )


def test_stale_attempt_cannot_complete_fail_or_lock_reclaimed_job(
    db: Session, settings: Settings
) -> None:
    seeded = seed_course_with_video(db)
    job_id = seed_media_job(
        db,
        course_id=seeded["courseId"],
        job_type="VIDEO_METADATA",
        video_id=seeded["videoId"],
    )
    first = claim_job(db, settings)
    assert first is not None and first.attempt_count == 1

    with Session(db.get_bind()) as other:
        other.execute(
            text("UPDATE media_jobs SET available_at = :now WHERE id = :job_id"),
            {"job_id": job_id, "now": utc_now() - timedelta(seconds=1)},
        )
        other.commit()
        assert recover_expired_leases(other, settings) == 1
        other.execute(
            text("UPDATE media_jobs SET available_at = :now WHERE id = :job_id"),
            {"job_id": job_id, "now": utc_now() - timedelta(seconds=1)},
        )
        other.commit()
        second = claim_job(other, settings)
        assert second is not None and second.attempt_count == 2

    assert complete_job(db, job_id) is False
    assert fail_job(db, job_id, "late", permanent=True) is False
    assert lock_ai_job(db, first) == (False, False)
    db.rollback()
    row = db.execute(
        text("SELECT status, attempt_count, last_error FROM media_jobs WHERE id = :job_id"),
        {"job_id": job_id},
    ).one()
    assert tuple(row) == ("RUNNING", 2, "WORKER_LEASE_EXPIRED")


def test_assist_claim_waits_for_active_asr(db: Session, settings: Settings) -> None:
    seeded = seed_course_with_video(db)
    asr_id = seed_media_job(
        db,
        course_id=seeded["courseId"],
        job_type="ASR",
        video_id=seeded["videoId"],
    )
    assist_id = seed_media_job(db, course_id=seeded["courseId"], job_type="LEARNING_ASSIST")

    claimed = claim_job(db, settings)
    assert claimed is not None and claimed.id == asr_id
    assert claim_job(db, settings) is None
    cancel_job(db, asr_id)

    claimed = claim_job(db, settings)
    assert claimed is not None and claimed.id == assist_id


def test_run_job_isolates_processor_crash(
    db: Session, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D-045 M9：处理器未捕获异常被收敛为可重试失败，不穿透主循环。"""
    from app import worker as worker_module

    seeded = seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=seed_category(db),
        with_curriculum=True,
    )
    job_id = seed_media_job(
        db,
        course_id=seeded["courseId"],
        job_type="COVER_EXTRACT",
        video_id=seeded["videoId"],
    )
    db.execute(text("UPDATE media_jobs SET status = 'RUNNING' WHERE id = :id"), {"id": job_id})
    db.commit()
    job = db.get(MediaJob, job_id)
    assert job is not None

    def _explode(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("processor exploded")

    monkeypatch.setattr(worker_module, "process_cover_job", _explode)
    worker_module.run_job(db, settings, job)  # 不得抛出

    row = db.execute(
        text("SELECT status, last_error FROM media_jobs WHERE id = :id"), {"id": job_id}
    ).one()
    assert row[0] == "RETRY_WAIT"
    assert row[1] == "PROCESSOR_CRASHED"
