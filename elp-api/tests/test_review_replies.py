"""P0-16B 讲师评价列表、归属与回复版本测试。"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from tests.test_courses_support import (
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
    seed_category,
    seed_course,
    seed_review,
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


def seed_review_course(db: Session, lecturer: str, title: str) -> dict[str, Any]:
    return seed_course(
        db,
        lecturer_id=user_id_of(db, lecturer),
        category_id=seed_category(db, name=f"评价回复-{title}"),
        status="PUBLISHED",
    )


def test_management_list_only_contains_own_courses_and_reply_state(
    actors: Any, db: Session
) -> None:
    owner = actors.login(LECTURER_A)
    other = actors.login(LECTURER_B)
    employee_id = user_id_of(db, EMPLOYEE)
    mine = seed_review_course(db, LECTURER_A, "本人课程")
    foreign = seed_review_course(db, LECTURER_B, "他人课程")
    my_review = seed_review(db, course_id=mine["courseId"], user_id=employee_id)
    seed_review(db, course_id=foreign["courseId"], user_id=employee_id)

    data = assert_ok(owner.client.get("/api/v1/management/reviews"))
    assert data["total"] == 1
    assert data["items"][0]["id"] == my_review
    assert data["items"][0]["reply"] is None
    assert data["items"][0]["version"] == 0
    assert other.client.get("/api/v1/management/reviews").status_code == 200


def test_reply_create_update_and_independent_version_conflict(actors: Any, db: Session) -> None:
    owner = actors.login(LECTURER_A)
    seeded = seed_review_course(db, LECTURER_A, "回复课程")
    review_id = seed_review(db, course_id=seeded["courseId"], user_id=user_id_of(db, EMPLOYEE))
    path = f"/api/v1/management/reviews/{review_id}/reply"

    created = assert_ok(
        owner.client.put(
            path,
            json={"content": "感谢反馈", "version": 0},
            headers=owner.headers(),
        )
    )
    assert created["version"] == 0
    updated = assert_ok(
        owner.client.put(
            path,
            json={"content": "更新回复", "version": 0},
            headers=owner.headers(),
        )
    )
    assert updated["version"] == 1
    assert updated["content"] == "更新回复"
    conflict = owner.client.put(
        path,
        json={"content": "过期回复", "version": 0},
        headers=owner.headers(),
    )
    payload = assert_error(conflict, 409, "VERSION_CONFLICT")
    assert payload["data"] == {"version": 1}
    assert (
        table_count(
            db, "review_replies", where="review_id = :review_id", params={"review_id": review_id}
        )
        == 1
    )


def test_other_lecturer_and_missing_review_are_rejected(actors: Any, db: Session) -> None:
    owner = actors.login(LECTURER_A)
    other = actors.login(LECTURER_B)
    seeded = seed_review_course(db, LECTURER_A, "归属课程")
    review_id = seed_review(db, course_id=seeded["courseId"], user_id=user_id_of(db, EMPLOYEE))
    assert_error(
        other.client.put(
            f"/api/v1/management/reviews/{review_id}/reply",
            json={"content": "越权", "version": 0},
            headers=other.headers(),
        ),
        403,
        "FORBIDDEN",
    )
    assert_error(
        owner.client.put(
            "/api/v1/management/reviews/00000000-0000-4000-8000-000000000099/reply",
            json={"content": "不存在", "version": 0},
            headers=owner.headers(),
        ),
        404,
        "NOT_FOUND",
    )


def test_hidden_review_remains_visible_to_owner_with_status(actors: Any, db: Session) -> None:
    owner = actors.login(LECTURER_A)
    seeded = seed_review_course(db, LECTURER_A, "隐藏评价课程")
    seed_review(
        db,
        course_id=seeded["courseId"],
        user_id=user_id_of(db, EMPLOYEE),
        moderation_status="HIDDEN",
    )
    data = assert_ok(owner.client.get("/api/v1/management/reviews"))
    assert data["items"][0]["moderationStatus"] == "HIDDEN"


def test_reply_requires_csrf_and_valid_length(actors: Any, db: Session) -> None:
    owner = actors.login(LECTURER_A)
    seeded = seed_review_course(db, LECTURER_A, "校验课程")
    review_id = seed_review(db, course_id=seeded["courseId"], user_id=user_id_of(db, EMPLOYEE))
    path = f"/api/v1/management/reviews/{review_id}/reply"
    assert_error(
        owner.client.put(path, json={"content": "无 CSRF", "version": 0}),
        403,
        "CSRF_TOKEN_MISSING",
    )
    assert_error(
        owner.client.put(
            path,
            json={"content": "   ", "version": 0},
            headers=owner.headers(),
        ),
        400,
        "VALIDATION_ERROR",
    )
