"""讲师评论列表、归属与多条回复测试。"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import Engine, text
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


def seed_comment_course(db: Session, lecturer: str, title: str) -> dict[str, Any]:
    return seed_course(
        db,
        lecturer_id=user_id_of(db, lecturer),
        category_id=seed_category(db, name=f"评论回复-{title}"),
        status="PUBLISHED",
    )


def test_management_list_only_contains_own_course_comments(actors: Any, db: Session) -> None:
    owner = actors.login(LECTURER_A)
    other = actors.login(LECTURER_B)
    employee_id = user_id_of(db, EMPLOYEE)
    mine = seed_comment_course(db, LECTURER_A, "本人课程")
    foreign = seed_comment_course(db, LECTURER_B, "他人课程")
    my_comment = seed_comment(db, course_id=mine["courseId"], user_id=employee_id)
    seed_comment(db, course_id=foreign["courseId"], user_id=employee_id)

    data = assert_ok(owner.client.get("/api/v1/management/comments"))
    assert data["total"] == 1
    assert data["items"][0]["id"] == my_comment
    assert data["items"][0]["replies"] == []
    assert data["items"][0]["version"] == 0
    assert other.client.get("/api/v1/management/comments").status_code == 200


def test_lecturer_can_create_multiple_replies_per_comment(actors: Any, db: Session) -> None:
    owner = actors.login(LECTURER_A)
    seeded = seed_comment_course(db, LECTURER_A, "多条回复课程")
    comment_id = seed_comment(
        db, course_id=seeded["courseId"], user_id=user_id_of(db, EMPLOYEE)
    )
    path = f"/api/v1/management/comments/{comment_id}/replies"

    first = assert_ok(
        owner.client.post(path, json={"content": "第一条回复"}, headers=owner.headers()),
        status_code=201,
    )
    second = assert_ok(
        owner.client.post(path, json={"content": "第二条回复"}, headers=owner.headers()),
        status_code=201,
    )
    assert first["id"] != second["id"]
    assert first["user"]["id"] == owner.user_id
    assert second["content"] == "第二条回复"
    reload(db)
    assert table_count(
        db,
        "course_comments",
        where="parent_id = :comment_id",
        params={"comment_id": comment_id},
    ) == 2
    data = assert_ok(owner.client.get("/api/v1/management/comments"))
    assert [reply["id"] for reply in data["items"][0]["replies"]] == [first["id"], second["id"]]


def test_comment_author_can_reply_to_own_comment(actors: Any, db: Session) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_comment_course(db, LECTURER_A, "自回复课程")
    comment_id = seed_comment(
        db, course_id=seeded["courseId"], user_id=employee.user_id
    )
    path = f"/api/v1/management/comments/{comment_id}/replies"

    reply = assert_ok(
        employee.client.post(path, json={"content": "作者自回复"}, headers=employee.headers()),
        status_code=201,
    )
    assert reply["user"]["id"] == employee.user_id
    assert reply["content"] == "作者自回复"
    reload(db)
    assert table_count(
        db,
        "course_comments",
        where="parent_id = :comment_id AND user_id = :user_id",
        params={"comment_id": comment_id, "user_id": employee.user_id},
    ) == 1
    other_comment_id = seed_comment(
        db, course_id=seeded["courseId"], user_id=user_id_of(db, LECTURER_B)
    )
    other_reply = assert_ok(
        employee.client.post(
            f"/api/v1/management/comments/{other_comment_id}/replies",
            json={"content": "回复他人评论"},
            headers=employee.headers(),
        ),
        status_code=201,
    )
    assert other_reply["user"]["id"] == employee.user_id


def test_any_user_with_comment_permission_can_reply_and_missing_is_rejected(
    actors: Any, db: Session
) -> None:
    owner = actors.login(LECTURER_A)
    other = actors.login(LECTURER_B)
    seeded = seed_comment_course(db, LECTURER_A, "归属课程")
    comment_id = seed_comment(
        db, course_id=seeded["courseId"], user_id=user_id_of(db, EMPLOYEE)
    )
    other_reply = assert_ok(
        other.client.post(
            f"/api/v1/management/comments/{comment_id}/replies",
            json={"content": "其他用户回复"},
            headers=other.headers(),
        ),
        status_code=201,
    )
    assert other_reply["user"]["id"] == other.user_id
    admin = actors.login(ADMIN)
    assert_error(
        admin.client.post(
            f"/api/v1/management/comments/{comment_id}/replies",
            json={"content": "无模块权限"},
            headers=admin.headers(),
        ),
        403,
        "FORBIDDEN",
    )
    assert_error(
        owner.client.post(
            "/api/v1/management/comments/00000000-0000-4000-8000-000000000099/replies",
            json={"content": "不存在"},
            headers=owner.headers(),
        ),
        404,
        "NOT_FOUND",
    )


def test_hidden_comment_remains_visible_to_owner_with_status(actors: Any, db: Session) -> None:
    owner = actors.login(LECTURER_A)
    seeded = seed_comment_course(db, LECTURER_A, "隐藏评论课程")
    seed_comment(
        db,
        course_id=seeded["courseId"],
        user_id=user_id_of(db, EMPLOYEE),
        moderation_status="HIDDEN",
    )
    data = assert_ok(owner.client.get("/api/v1/management/comments"))
    assert data["items"][0]["moderationStatus"] == "HIDDEN"


def test_reply_requires_csrf_and_valid_length(actors: Any, db: Session) -> None:
    owner = actors.login(LECTURER_A)
    seeded = seed_comment_course(db, LECTURER_A, "校验课程")
    comment_id = seed_comment(
        db, course_id=seeded["courseId"], user_id=user_id_of(db, EMPLOYEE)
    )
    path = f"/api/v1/management/comments/{comment_id}/replies"
    assert_error(
        owner.client.post(path, json={"content": "无 CSRF"}),
        403,
        "CSRF_TOKEN_MISSING",
    )
    assert_error(
        owner.client.post(
            path,
            json={"content": "   "},
            headers=owner.headers(),
        ),
        400,
        "VALIDATION_ERROR",
    )
    assert db.scalar(
        text("SELECT COUNT(*) FROM course_comments WHERE parent_id=:comment_id"),
        {"comment_id": comment_id},
    ) == 0


def test_multilevel_replies_support_arbitrary_depth_and_lecturer_flag(
    actors: Any, db: Session
) -> None:
    owner = actors.login(LECTURER_A)
    employee = actors.login(EMPLOYEE)
    other_lecturer = actors.login(LECTURER_B)
    seeded = seed_comment_course(db, LECTURER_A, "多层回复课程")
    root_id = seed_comment(db, course_id=seeded["courseId"], user_id=employee.user_id)

    l1 = assert_ok(
        owner.client.post(
            f"/api/v1/management/comments/{root_id}/replies",
            json={"content": "讲师一层回复"},
            headers=owner.headers(),
        ),
        status_code=201,
    )
    assert l1["parentId"] == root_id
    assert l1["isLecturerReply"] is True

    l2 = assert_ok(
        employee.client.post(
            f"/api/v1/management/comments/{l1['id']}/replies",
            json={"content": "学员二层回复"},
            headers=employee.headers(),
        ),
        status_code=201,
    )
    assert l2["parentId"] == l1["id"]
    assert l2["isLecturerReply"] is False

    l3 = assert_ok(
        other_lecturer.client.post(
            f"/api/v1/management/comments/{l2['id']}/replies",
            json={"content": "他人讲师三层回复"},
            headers=other_lecturer.headers(),
        ),
        status_code=201,
    )
    assert l3["parentId"] == l2["id"]
    assert l3["isLecturerReply"] is False

    public = assert_ok(employee.client.get(f"/api/v1/courses/{seeded['courseId']}/comments"))
    assert public["total"] == 1
    tree_l1 = public["items"][0]["replies"][0]
    assert tree_l1["id"] == l1["id"] and tree_l1["isLecturerReply"] is True
    tree_l2 = tree_l1["replies"][0]
    assert tree_l2["id"] == l2["id"] and tree_l2["isLecturerReply"] is False
    tree_l3 = tree_l2["replies"][0]
    assert tree_l3["id"] == l3["id"] and tree_l3["isLecturerReply"] is False
