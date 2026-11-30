"""管理员评论处置、幂等、版本与评分隔离测试。"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session, sessionmaker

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
    seed_category,
    seed_comment,
    seed_course,
    seed_rating,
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


def seed_comment_course(db: Session) -> dict[str, Any]:
    return seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=seed_category(db, name="处置评论分类"),
        status="PUBLISHED",
    )


def test_hide_restore_updates_public_comments_but_not_ratings(
    actors: Any, db: Session
) -> None:
    admin = actors.login(ADMIN)
    employee = actors.login(EMPLOYEE)
    seeded = seed_comment_course(db)
    comment_id = seed_comment(db, course_id=seeded["courseId"], user_id=employee.user_id)
    seed_rating(db, course_id=seeded["courseId"], user_id=employee.user_id, rating=5)
    path = f"/api/v1/admin/comments/{comment_id}/moderation"

    hidden = assert_ok(
        admin.client.post(
            path,
            json={"action": "HIDE", "reason": "内容违规", "version": 0},
            headers=admin.headers({"Idempotency-Key": "hide-key"}),
        )
    )
    assert hidden == {"moderationStatus": "HIDDEN", "moderationVersion": 1}
    public = assert_ok(employee.client.get(f"/api/v1/courses/{seeded['courseId']}/comments"))
    assert public["total"] == 1
    assert public["items"][0]["moderationStatus"] == "HIDDEN"
    rating = assert_ok(employee.client.get(f"/api/v1/courses/{seeded['courseId']}/rating"))
    assert rating["summary"]["ratingCount"] == 1
    assert table_count(db, "course_comment_moderation_records") == 1

    restored = assert_ok(
        admin.client.post(
            path,
            json={"action": "RESTORE", "reason": "复核通过", "version": 1},
            headers=admin.headers({"Idempotency-Key": "restore-key"}),
        )
    )
    assert restored == {"moderationStatus": "VISIBLE", "moderationVersion": 2}
    public = assert_ok(employee.client.get(f"/api/v1/courses/{seeded['courseId']}/comments"))
    assert public["items"][0]["moderationStatus"] == "VISIBLE"
    assert table_count(db, "course_comment_moderation_records") == 2


def test_moderation_idempotency_missing_replay_and_conflict(actors: Any, db: Session) -> None:
    admin = actors.login(ADMIN)
    seeded = seed_comment_course(db)
    comment_id = seed_comment(
        db, course_id=seeded["courseId"], user_id=user_id_of(db, EMPLOYEE)
    )
    path = f"/api/v1/admin/comments/{comment_id}/moderation"
    body = {"action": "HIDE", "reason": "违规", "version": 0}

    assert_error(
        admin.client.post(path, json=body, headers=admin.headers()), 400, "INVALID_REQUEST"
    )
    first = assert_ok(
        admin.client.post(path, json=body, headers=admin.headers({"Idempotency-Key": "same"}))
    )
    replay = assert_ok(
        admin.client.post(path, json=body, headers=admin.headers({"Idempotency-Key": "same"}))
    )
    assert replay == first
    conflict = admin.client.post(
        path,
        json={**body, "reason": "不同原因"},
        headers=admin.headers({"Idempotency-Key": "same"}),
    )
    assert_error(conflict, 409, "IDEMPOTENCY_CONFLICT")
    assert table_count(db, "course_comment_moderation_records") == 1


def test_moderation_version_and_invalid_transition(actors: Any, db: Session) -> None:
    admin = actors.login(ADMIN)
    seeded = seed_comment_course(db)
    comment_id = seed_comment(
        db, course_id=seeded["courseId"], user_id=user_id_of(db, EMPLOYEE)
    )
    path = f"/api/v1/admin/comments/{comment_id}/moderation"
    assert_ok(
        admin.client.post(
            path,
            json={"action": "HIDE", "reason": "违规", "version": 0},
            headers=admin.headers({"Idempotency-Key": "hide"}),
        )
    )
    stale = admin.client.post(
        path,
        json={"action": "HIDE", "reason": "再次隐藏", "version": 0},
        headers=admin.headers({"Idempotency-Key": "stale"}),
    )
    payload = assert_error(stale, 409, "VERSION_CONFLICT")
    assert payload["data"] == {"version": 1}
    invalid = admin.client.post(
        path,
        json={"action": "HIDE", "reason": "重复隐藏", "version": 1},
        headers=admin.headers({"Idempotency-Key": "invalid"}),
    )
    assert_error(invalid, 409, "INVALID_STATE_TRANSITION")


def test_moderation_records_are_append_only(actors: Any, db: Session) -> None:
    admin = actors.login(ADMIN)
    seeded = seed_comment_course(db)
    comment_id = seed_comment(
        db, course_id=seeded["courseId"], user_id=user_id_of(db, EMPLOYEE)
    )
    assert_ok(
        admin.client.post(
            f"/api/v1/admin/comments/{comment_id}/moderation",
            json={"action": "HIDE", "reason": "违规", "version": 0},
            headers=admin.headers({"Idempotency-Key": "append"}),
        )
    )
    with pytest.raises(DBAPIError):
        db.execute(text("UPDATE course_comment_moderation_records SET reason = '改写'"))
        db.commit()


def test_moderation_requires_permission_and_existing_comment(actors: Any, db: Session) -> None:
    admin = actors.login(ADMIN)
    lecturer = actors.login(LECTURER_A)
    seeded = seed_comment_course(db)
    comment_id = seed_comment(
        db, course_id=seeded["courseId"], user_id=user_id_of(db, EMPLOYEE)
    )
    assert_error(
        lecturer.client.post(
            f"/api/v1/admin/comments/{comment_id}/moderation",
            json={"action": "HIDE", "reason": "越权", "version": 0},
            headers=lecturer.headers({"Idempotency-Key": "forbidden"}),
        ),
        403,
        "FORBIDDEN",
    )
    assert_error(
        admin.client.post(
            "/api/v1/admin/comments/00000000-0000-4000-8000-000000000099/moderation",
            json={"action": "HIDE", "reason": "不存在", "version": 0},
            headers=admin.headers({"Idempotency-Key": "missing"}),
        ),
        404,
        "NOT_FOUND",
    )
