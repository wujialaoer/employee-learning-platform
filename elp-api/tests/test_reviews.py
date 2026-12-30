"""独立评分与无限评论查询、提交、聚合和用户隔离测试。"""

from __future__ import annotations

from collections.abc import Iterator
from threading import Event, Thread
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import Engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from tests.test_courses_support import (
    ADMIN,
    EMPLOYEE,
    LECTURER_A,
    LECTURER_B,
    ActorFactory,
    actor_factory,
    assert_error,
    assert_ok,
    build_application,
    isolated_database,
    isolated_engine,
    reload,
    seed_category,
    seed_comment,
    seed_course,
    seed_rating,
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


def seed_published(db: Session) -> dict[str, Any]:
    return seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=seed_category(db, name="评分评论分类"),
        status="PUBLISHED",
    )


def test_rating_summary_and_my_rating_are_user_isolated(actors: Any, db: Session) -> None:
    employee = actors.login(EMPLOYEE)
    other = actors.login(LECTURER_A)
    seeded = seed_published(db)
    seed_rating(db, course_id=seeded["courseId"], user_id=employee.user_id, rating=10)
    seed_rating(db, course_id=seeded["courseId"], user_id=other.user_id, rating=8)
    seed_comment(
        db,
        course_id=seeded["courseId"],
        user_id=user_id_of(db, LECTURER_B),
        moderation_status="HIDDEN",
    )

    response = employee.client.get(f"/api/v1/courses/{seeded['courseId']}/rating")
    data = assert_ok(response)
    assert data["summary"]["ratingCount"] == 2
    assert data["summary"]["averageRating"] == 9.0
    assert data["summary"]["ratingDistribution"] == {
        str(score): (1 if score in {8, 10} else 0) for score in range(1, 11)
    }
    assert data["myRating"] == 10
    assert response.headers["cache-control"] == "no-store"


def test_public_average_rating_uses_half_up(actors: Any, db: Session) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_published(db)
    for username, rating in (
        (EMPLOYEE, 8),
        (LECTURER_A, 8),
        (LECTURER_B, 8),
        (ADMIN, 9),
    ):
        seed_rating(
            db,
            course_id=seeded["courseId"],
            user_id=user_id_of(db, username),
            rating=rating,
        )

    data = assert_ok(employee.client.get(f"/api/v1/courses/{seeded['courseId']}/rating"))
    assert data["summary"]["ratingCount"] == 4
    assert data["summary"]["averageRating"] == 8.3


def test_rating_is_create_once_per_user(actors: Any, db: Session) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_published(db)
    path = f"/api/v1/courses/{seeded['courseId']}/rating"

    first = assert_ok(
        employee.client.put(path, json={"rating": 10}, headers=employee.headers())
    )
    assert_error(
        employee.client.put(path, json={"rating": 1}, headers=employee.headers()),
        409,
        "RATING_ALREADY_EXISTS",
    )
    assert first["myRating"] == 10
    reload(db)
    assert db.scalar(
        text("SELECT rating FROM course_ratings WHERE course_id=:course_id AND user_id=:user_id"),
        {"course_id": seeded["courseId"], "user_id": employee.user_id},
    ) == 10
    assert db.scalar(
        text("SELECT COUNT(*) FROM course_ratings WHERE course_id=:course_id AND user_id=:user_id"),
        {"course_id": seeded["courseId"], "user_id": employee.user_id},
    ) == 1


def test_rating_rechecks_course_after_concurrent_offline(
    actors: Any,
    db: Session,
    database: sessionmaker[Session],
    engine: Engine,
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_published(db)
    path = f"/api/v1/courses/{seeded['courseId']}/rating"
    query_started = Event()
    stale_read_executed = Event()
    release_stale_read = Event()
    uses_row_lock = False

    def is_course_lookup(statement: str) -> bool:
        normalized = " ".join(statement.upper().split())
        return (
            "FROM COURSES" in normalized
            and "WHERE COURSES.ID" in normalized
            and ("COURSES.STATUS" in normalized or "FOR UPDATE" in normalized)
        )

    def before_cursor_execute(_conn, _cursor, statement, _parameters, _context, _executemany):
        nonlocal uses_row_lock
        if is_course_lookup(statement):
            uses_row_lock = "FOR UPDATE" in statement.upper()
            query_started.set()

    def after_cursor_execute(_conn, _cursor, statement, _parameters, _context, _executemany):
        if is_course_lookup(statement) and "FOR UPDATE" not in statement.upper():
            stale_read_executed.set()
            release_stale_read.wait(5)

    responses: list[Any] = []

    def submit() -> None:
        responses.append(
            employee.client.put(path, json={"rating": 10}, headers=employee.headers())
        )

    lock_session = database()
    thread = Thread(target=submit, daemon=True)
    event.listen(engine, "before_cursor_execute", before_cursor_execute)
    event.listen(engine, "after_cursor_execute", after_cursor_execute)
    try:
        lock_session.execute(
            text("SELECT id FROM courses WHERE id=:course_id FOR UPDATE"),
            {"course_id": seeded["courseId"]},
        )
        thread.start()
        assert query_started.wait(5)
        if not uses_row_lock:
            assert stale_read_executed.wait(5)
        lock_session.execute(
            text("UPDATE courses SET status='OFFLINE' WHERE id=:course_id"),
            {"course_id": seeded["courseId"]},
        )
        lock_session.commit()
    finally:
        release_stale_read.set()
        thread.join(5)
        event.remove(engine, "before_cursor_execute", before_cursor_execute)
        event.remove(engine, "after_cursor_execute", after_cursor_execute)
        lock_session.close()

    assert not thread.is_alive()
    assert len(responses) == 1
    assert_error(responses[0], 404, "COURSE_NOT_FOUND")
    assert db.scalar(
        text("SELECT COUNT(*) FROM course_ratings WHERE course_id=:course_id"),
        {"course_id": seeded["courseId"]},
    ) == 0


def test_comments_are_unlimited_and_hidden_comments_are_not_in_public_list(
    actors: Any, db: Session
) -> None:
    employee = actors.login(EMPLOYEE)
    other = actors.login(LECTURER_A)
    seeded = seed_published(db)
    path = f"/api/v1/courses/{seeded['courseId']}/comments"
    created_ids = []
    for content in ("第一条评论", "第二条评论", "第三条评论"):
        created = assert_ok(
            employee.client.post(path, json={"content": content}, headers=employee.headers()),
            status_code=201,
        )
        created_ids.append(created["id"])
    hidden = seed_comment(
        db,
        course_id=seeded["courseId"],
        user_id=other.user_id,
        content="隐藏评论",
        moderation_status="HIDDEN",
    )

    employee_data = assert_ok(employee.client.get(path))
    other_data = assert_ok(other.client.get(path))
    assert employee_data["total"] == 3
    assert [item["id"] for item in employee_data["items"]] == list(reversed(created_ids))
    assert hidden not in [item["id"] for item in employee_data["items"]]
    # 1222 口径：隐藏评价仅管理端可见，作者本人在公开列表亦不可见。
    assert other_data["total"] == 3
    assert hidden not in [item["id"] for item in other_data["items"]]


def test_nonpublished_course_and_missing_permission_are_rejected(
    actors: Any, db: Session
) -> None:
    employee = actors.login(EMPLOYEE)
    admin = actors.login(ADMIN)
    draft = seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=seed_category(db, name="草稿分类"),
        status="DRAFT",
    )
    published = seed_published(db)

    assert_error(
        employee.client.get(f"/api/v1/courses/{draft['courseId']}/rating"),
        404,
        "COURSE_NOT_FOUND",
    )
    assert_error(
        admin.client.get(f"/api/v1/courses/{published['courseId']}/rating"),
        403,
        "FORBIDDEN",
    )
    assert_error(
        employee.client.get(f"/api/v1/courses/{draft['courseId']}/comments"),
        404,
        "COURSE_NOT_FOUND",
    )


def test_rating_and_comment_writes_require_csrf_and_validate_input(
    actors: Any, db: Session
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_published(db)
    rating_path = f"/api/v1/courses/{seeded['courseId']}/rating"
    comment_path = f"/api/v1/courses/{seeded['courseId']}/comments"

    assert_error(
        employee.client.put(rating_path, json={"rating": 5}),
        403,
        "CSRF_TOKEN_MISSING",
    )
    assert_error(
        employee.client.put(
            rating_path,
            json={"rating": 11},
            headers=employee.headers(),
        ),
        400,
        "VALIDATION_ERROR",
    )
    assert_error(
        employee.client.post(comment_path, json={"content": "无 CSRF"}),
        403,
        "CSRF_TOKEN_MISSING",
    )
    assert_error(
        employee.client.post(
            comment_path,
            json={"content": "   "},
            headers=employee.headers(),
        ),
        400,
        "VALIDATION_ERROR",
    )
