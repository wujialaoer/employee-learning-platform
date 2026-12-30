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


def test_hide_restore_updates_public_comments_subtree_and_ratings(
    actors: Any, db: Session
) -> None:
    admin = actors.login(ADMIN)
    employee = actors.login(EMPLOYEE)
    lecturer = actors.login(LECTURER_A)
    seeded = seed_comment_course(db)
    comment_id = seed_comment(db, course_id=seeded["courseId"], user_id=employee.user_id)
    seed_rating(db, course_id=seeded["courseId"], user_id=employee.user_id, rating=4)
    seed_rating(db, course_id=seeded["courseId"], user_id=lecturer.user_id, rating=10)
    # 构造多层回复子树：讲师回复根评论，学员再回复讲师回复
    first_reply = assert_ok(
        lecturer.client.post(
            f"/api/v1/management/comments/{comment_id}/replies",
            json={"content": "一层讲师回复"},
            headers=lecturer.headers(),
        ),
        status_code=201,
    )
    assert first_reply["isLecturerReply"] is True
    nested_reply = assert_ok(
        employee.client.post(
            f"/api/v1/management/comments/{first_reply['id']}/replies",
            json={"content": "二层追问回复"},
            headers=employee.headers(),
        ),
        status_code=201,
    )
    assert nested_reply["parentId"] == first_reply["id"]
    assert nested_reply["isLecturerReply"] is False

    before_rating = assert_ok(employee.client.get(f"/api/v1/courses/{seeded['courseId']}/rating"))
    assert before_rating["summary"]["ratingCount"] == 2
    assert before_rating["summary"]["averageRating"] == 7.0

    path = f"/api/v1/admin/comments/{comment_id}/moderation"
    hidden = assert_ok(
        admin.client.post(
            path,
            json={"action": "HIDE", "reason": "内容违规", "version": 0},
            headers=admin.headers({"Idempotency-Key": "hide-key"}),
        )
    )
    assert hidden == {"moderationStatus": "HIDDEN", "moderationVersion": 1}

    # 隐藏后：公开列表不可见（含多层回复子树）、平均评分排除该用户评分、管理端仍可见完整子树
    public = assert_ok(employee.client.get(f"/api/v1/courses/{seeded['courseId']}/comments"))
    assert public["total"] == 0
    assert public["items"] == []
    rating_hidden = assert_ok(employee.client.get(f"/api/v1/courses/{seeded['courseId']}/rating"))
    assert rating_hidden["summary"]["ratingCount"] == 1
    assert rating_hidden["summary"]["averageRating"] == 10.0
    admin_list = assert_ok(admin.client.get("/api/v1/admin/comments"))
    assert admin_list["items"][0]["moderationStatus"] == "HIDDEN"
    assert admin_list["items"][0]["replies"][0]["replies"][0]["content"] == "二层追问回复"
    assert table_count(db, "course_comment_moderation_records") == 1

    # 恢复后：公开列表重新展示完整多层子树，平均评分重新计入
    restored = assert_ok(
        admin.client.post(
            path,
            json={"action": "RESTORE", "reason": "复核通过", "version": 1},
            headers=admin.headers({"Idempotency-Key": "restore-key"}),
        )
    )
    assert restored == {"moderationStatus": "VISIBLE", "moderationVersion": 2}
    public_restored = assert_ok(
        employee.client.get(f"/api/v1/courses/{seeded['courseId']}/comments")
    )
    assert public_restored["total"] == 1
    assert public_restored["items"][0]["moderationStatus"] == "VISIBLE"
    assert public_restored["items"][0]["replies"][0]["isLecturerReply"] is True
    assert public_restored["items"][0]["replies"][0]["replies"][0]["content"] == "二层追问回复"
    rating_restored = assert_ok(employee.client.get(f"/api/v1/courses/{seeded['courseId']}/rating"))
    assert rating_restored["summary"]["ratingCount"] == 2
    assert rating_restored["summary"]["averageRating"] == 7.0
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
