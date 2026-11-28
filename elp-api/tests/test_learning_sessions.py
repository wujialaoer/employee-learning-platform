"""P0-13A 学习会话复用、滑动 TTL、替代与播放选择测试。"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta
from typing import Any
from uuid import uuid4

import pytest
from fastapi import FastAPI
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import utc_now
from app.services import learning_sessions as session_service
from tests.test_courses_support import (
    ADMIN,
    EMPLOYEE,
    LECTURER_A,
    ActorFactory,
    actor_factory,
    assert_error,
    assert_ok,
    build_application,
    isolated_database,
    isolated_engine,
    learning_table_counts,
    move_course_status,
    seed_category,
    seed_course,
    seed_curriculum,
    seed_video_progress,
    table_count,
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
def application(database: sessionmaker[Session]) -> FastAPI:
    return build_application(database)


@pytest.fixture
def actors(application: FastAPI) -> Iterator[ActorFactory]:
    with actor_factory(application) as factory:
        yield factory


def seed_published(db: Session, *, two_videos: bool = False) -> dict[str, Any]:
    seeded = seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=seed_category(db, name=f"学习会话-{two_videos}"),
        with_curriculum=True,
    )
    if two_videos:
        second = seed_curriculum(
            db,
            course_id=seeded["courseId"],
            chapter_title="第二章",
            chapter_sort_order=2,
        )
        seeded["secondVideoId"] = second["videoId"]
    move_course_status(db, course_id=seeded["courseId"], status="PUBLISHED")
    return seeded


def create_session(actor: ActorFactory, course_id: str, key: str, video_id: str | None = None):
    body: dict[str, Any] = {"sessionKey": key}
    if video_id is not None:
        body["videoId"] = video_id
    return actor.client.post(
        f"/api/v1/courses/{course_id}/learning-sessions",
        json=body,
        headers=actor.headers(),
    )


def test_same_key_reuses_session_and_slides_expiry(
    actors: Any, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_published(db)
    key = str(uuid4())
    first = assert_ok(create_session(employee, seeded["courseId"], key))
    monkeypatch.setattr(session_service, "utc_now", lambda: utc_now() + timedelta(minutes=20))

    second = assert_ok(create_session(employee, seeded["courseId"], key))
    assert second["sessionId"] == first["sessionId"]
    assert second["expiresAt"] > first["expiresAt"]
    assert table_count(db, "learning_sessions") == 1


def test_new_key_supersedes_old_active_session(actors: Any, db: Session) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_published(db)
    first = assert_ok(create_session(employee, seeded["courseId"], str(uuid4())))
    second = assert_ok(create_session(employee, seeded["courseId"], str(uuid4())))
    assert second["sessionId"] != first["sessionId"]
    rows = db.execute(
        text("SELECT id, status, superseded_by FROM learning_sessions ORDER BY started_at")
    ).all()
    assert [(row[1], row[2]) for row in rows] == [
        ("SUPERSEDED", second["sessionId"]),
        ("ACTIVE", None),
    ]
    assert (
        table_count(
            db,
            "learning_sessions",
            where="status = 'ACTIVE'",
        )
        == 1
    )


def test_expired_same_key_creates_new_session(
    actors: Any, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_published(db)
    key = str(uuid4())
    first = assert_ok(create_session(employee, seeded["courseId"], key))
    monkeypatch.setattr(session_service, "utc_now", lambda: utc_now() + timedelta(minutes=31))
    second = assert_ok(create_session(employee, seeded["courseId"], key))
    assert second["sessionId"] != first["sessionId"]


def test_video_selection_prefers_recent_incomplete_and_preserves_sequence(
    actors: Any, db: Session
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_published(db, two_videos=True)
    seed_video_progress(
        db,
        user_id=employee.user_id,
        course_id=seeded["courseId"],
        video_id=seeded["videoId"],
        status="COMPLETED",
    )
    db.execute(
        text("UPDATE video_progress SET last_sequence = 7 WHERE video_id = :video_id"),
        {"video_id": seeded["videoId"]},
    )
    db.commit()

    data = assert_ok(create_session(employee, seeded["courseId"], str(uuid4())))
    assert data["currentVideo"]["id"] == seeded["secondVideoId"]
    assert data["nextSequence"] == 1
    assert data["playback"]["startMode"] == "RESUME"

    completed = assert_ok(
        create_session(employee, seeded["courseId"], str(uuid4()), seeded["videoId"])
    )
    assert completed["nextSequence"] == 8
    assert completed["playback"] == {
        "completed": True,
        "startMode": "FROM_START",
        "recommendedStartSec": 0,
        "resumePositionSec": 600,
    }


def test_preview_does_not_create_learning_session(actors: Any, db: Session) -> None:
    owner = actors.login(LECTURER_A)
    seeded = seed_published(db)
    before = learning_table_counts(db)
    assert_ok(owner.client.get(f"/api/v1/management/courses/{seeded['courseId']}/preview"))
    assert learning_table_counts(db) == before


def test_permission_nonpublished_and_invalid_video_are_rejected(actors: Any, db: Session) -> None:
    employee = actors.login(EMPLOYEE)
    admin = actors.login(ADMIN)
    published = seed_published(db)
    draft = seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=seed_category(db, name="草稿会话"),
        status="DRAFT",
    )
    assert_error(create_session(admin, published["courseId"], str(uuid4())), 403, "FORBIDDEN")
    assert_error(create_session(employee, draft["courseId"], str(uuid4())), 404, "COURSE_NOT_FOUND")
    assert_error(
        create_session(
            employee,
            published["courseId"],
            str(uuid4()),
            "00000000-0000-4000-8000-000000000099",
        ),
        404,
        "NOT_FOUND",
    )


def test_database_unique_slot_rejects_second_active_session(db: Session) -> None:
    seeded = seed_published(db)
    user_id = user_id_of(db, EMPLOYEE)
    now = utc_now()
    db.execute(
        text(
            "INSERT INTO learning_sessions"
            " (id, user_id, course_id, session_key, current_video_id, status, started_at,"
            "  last_activity_at, expires_at)"
            " VALUES (:id, :user_id, :course_id, :key, :video_id, 'ACTIVE', :now, :now, :expiry)"
        ),
        {
            "id": str(uuid4()),
            "user_id": user_id,
            "course_id": seeded["courseId"],
            "key": str(uuid4()),
            "video_id": seeded["videoId"],
            "now": now,
            "expiry": now + timedelta(minutes=30),
        },
    )
    db.commit()
    with pytest.raises(DBAPIError):
        db.execute(
            text(
                "INSERT INTO learning_sessions"
                " (id, user_id, course_id, session_key, current_video_id, status, started_at,"
                "  last_activity_at, expires_at)"
                " VALUES (:id, :user_id, :course_id, :key, :video_id, 'ACTIVE',"
                "  :now, :now, :expiry)"
            ),
            {
                "id": str(uuid4()),
                "user_id": user_id,
                "course_id": seeded["courseId"],
                "key": str(uuid4()),
                "video_id": seeded["videoId"],
                "now": now,
                "expiry": now + timedelta(minutes=30),
            },
        )
        db.commit()
