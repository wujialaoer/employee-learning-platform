"""P0-06A 原始视频配额计算测试。"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.services.media_cleanup import cleanup_video, write_operation_log
from app.services.session import AuthError
from app.services.video_quota import ensure_capacity, quota_snapshot, used_bytes
from tests.test_courses_support import (
    LECTURER_A,
    LECTURER_B,
    isolated_database,
    isolated_engine,
    seed_category,
    seed_course,
    seed_curriculum,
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


def test_used_bytes_counts_all_retained_raw_videos_for_the_lecturer(db: Session) -> None:
    lecturer_a = user_id_of(db, LECTURER_A)
    lecturer_b = user_id_of(db, LECTURER_B)
    category_id = seed_category(db)
    seed_course(db, lecturer_id=lecturer_a, category_id=category_id, with_curriculum=True)
    seed_course(db, lecturer_id=lecturer_a, category_id=category_id, with_curriculum=True)
    seed_course(db, lecturer_id=lecturer_b, category_id=category_id, with_curriculum=True)

    assert used_bytes(db, lecturer_a) == 2 * 1_048_576
    assert used_bytes(db, lecturer_b) == 1_048_576
    snapshot = quota_snapshot(db, lecturer_a)
    assert snapshot.quotaBytes == get_settings().max_user_storage_bytes
    assert snapshot.usedBytes == 2 * 1_048_576


def test_capacity_check_accepts_exact_limit_and_rejects_overflow(db: Session) -> None:
    lecturer_id = user_id_of(db, LECTURER_A)
    quota = get_settings().max_user_storage_bytes
    accepted = ensure_capacity(db, lecturer_id, quota)
    assert accepted.usedBytes == 0

    with pytest.raises(AuthError) as captured:
        ensure_capacity(db, lecturer_id, quota + 1)
    assert captured.value.status_code == 413
    assert captured.value.code == "STORAGE_QUOTA_EXCEEDED"


def test_failed_raw_is_counted_until_storage_cleanup_is_confirmed(db: Session) -> None:
    lecturer_id = user_id_of(db, LECTURER_A)
    category_id = seed_category(db)
    seeded = seed_course(db, lecturer_id=lecturer_id, category_id=category_id)
    curriculum = seed_curriculum(db, course_id=seeded["courseId"], video_status="UPLOADING")
    db.execute(
        text(
            "UPDATE videos SET status = 'FAILED', failure_reason = 'TEST' WHERE id = :video_id"
        ),
        {"video_id": curriculum["videoId"]},
    )
    db.commit()
    assert used_bytes(db, lecturer_id) == 1_048_576


def test_deleted_video_quota_is_released_only_after_object_cleanup(db: Session) -> None:
    lecturer_id = user_id_of(db, LECTURER_A)
    category_id = seed_category(db)
    seeded = seed_course(db, lecturer_id=lecturer_id, category_id=category_id, with_curriculum=True)
    object_key = db.execute(
        text("SELECT object_key FROM videos WHERE id = :video_id"),
        {"video_id": seeded["videoId"]},
    ).scalar_one()
    assert used_bytes(db, lecturer_id) == 1_048_576

    cleanup_video(
        db,
        course_id=seeded["courseId"],
        video_id=seeded["videoId"],
        object_key=str(object_key),
        operator_id=lecturer_id,
        request_id="test-quota-cleanup",
    )
    db.commit()
    assert used_bytes(db, lecturer_id) == 1_048_576

    write_operation_log(
        db,
        operator_id=lecturer_id,
        action="OBJECT_CLEANUP_SUCCEEDED",
        target_type="object",
        target_id=seeded["videoId"],
        detail={"objectKey": str(object_key), "retryable": False},
        request_id="test-object-cleanup",
    )
    db.commit()
    assert used_bytes(db, lecturer_id) == 0
