"""P0-16A 公开评价查询、提交、聚合与用户隔离测试。"""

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
    seed_category,
    seed_course,
    seed_review,
    seed_review_reply,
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
        category_id=seed_category(db, name="评价分类"),
        status="PUBLISHED",
    )


def seed_rated_review(
    db: Session,
    *,
    course_id: str,
    user_id: str,
    rating: int,
    moderation_status: str = "VISIBLE",
) -> str:
    review_id = seed_review(
        db,
        course_id=course_id,
        user_id=user_id,
        moderation_status=moderation_status,
    )
    db.execute(
        text("UPDATE course_reviews SET rating = :rating WHERE id = :review_id"),
        {"rating": rating, "review_id": review_id},
    )
    db.commit()
    return review_id


def test_public_summary_list_and_my_review_are_user_isolated(
    actors: Any, db: Session
) -> None:
    employee = actors.login(EMPLOYEE)
    other = actors.login(LECTURER_A)
    seeded = seed_published(db)
    mine = seed_rated_review(db, course_id=seeded["courseId"], user_id=employee.user_id, rating=5)
    seed_rated_review(db, course_id=seeded["courseId"], user_id=other.user_id, rating=3)
    seed_review_reply(db, review_id=mine, lecturer_id=other.user_id)

    response = employee.client.get(f"/api/v1/courses/{seeded['courseId']}/reviews")
    data = assert_ok(response)
    assert data["summary"]["reviewCount"] == 2
    assert data["summary"]["averageRating"] == 4.0
    assert data["summary"]["ratingDistribution"] == {"1": 0, "2": 0, "3": 1, "4": 0, "5": 1}
    assert data["myReview"]["id"] == mine
    assert data["myReview"]["reply"]["content"] == "感谢反馈。"
    assert len(data["items"]) == 2
    assert response.headers["cache-control"] == "no-store"


def test_hidden_review_is_excluded_from_public_aggregation_but_visible_to_owner(
    actors: Any, db: Session
) -> None:
    employee = actors.login(EMPLOYEE)
    other = actors.login(LECTURER_A)
    seeded = seed_published(db)
    hidden = seed_rated_review(
        db,
        course_id=seeded["courseId"],
        user_id=employee.user_id,
        rating=1,
        moderation_status="HIDDEN",
    )
    seed_rated_review(db, course_id=seeded["courseId"], user_id=other.user_id, rating=5)

    data = assert_ok(employee.client.get(f"/api/v1/courses/{seeded['courseId']}/reviews"))
    assert data["summary"]["reviewCount"] == 1
    assert data["summary"]["averageRating"] == 5.0
    assert data["summary"]["ratingDistribution"]["1"] == 0
    assert [item["id"] for item in data["items"]] != [hidden]
    assert data["myReview"]["id"] == hidden
    assert data["myReview"]["moderationStatus"] == "HIDDEN"


def test_submit_review_and_duplicate_conflict(actors: Any, db: Session) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_published(db)
    path = f"/api/v1/courses/{seeded['courseId']}/reviews"

    created = assert_ok(
        employee.client.post(
            path,
            json={"rating": 4, "content": "课程内容清楚"},
            headers=employee.headers(),
        ),
        status_code=201,
    )
    assert created["rating"] == 4
    assert created["content"] == "课程内容清楚"
    assert created["moderationStatus"] == "VISIBLE"

    duplicate = employee.client.post(
        path,
        json={"rating": 5, "content": "重复评价"},
        headers=employee.headers(),
    )
    assert_error(duplicate, 409, "REVIEW_ALREADY_EXISTS")


def test_rating_filter_and_pagination_only_count_visible_reviews(
    actors: Any, db: Session
) -> None:
    employee = actors.login(EMPLOYEE)
    other = actors.login(LECTURER_A)
    seeded = seed_published(db)
    seed_rated_review(db, course_id=seeded["courseId"], user_id=employee.user_id, rating=5)
    seed_rated_review(db, course_id=seeded["courseId"], user_id=other.user_id, rating=4)
    seed_rated_review(
        db,
        course_id=seeded["courseId"],
        user_id=user_id_of(db, LECTURER_B),
        rating=5,
        moderation_status="HIDDEN",
    )

    data = assert_ok(
        employee.client.get(
            f"/api/v1/courses/{seeded['courseId']}/reviews",
            params={"rating": 5, "page": 1, "pageSize": 1},
        )
    )
    assert data["total"] == 1
    assert data["totalPages"] == 1
    assert len(data["items"]) == 1
    assert data["items"][0]["rating"] == 5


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
        employee.client.get(f"/api/v1/courses/{draft['courseId']}/reviews"),
        404,
        "COURSE_NOT_FOUND",
    )
    assert_error(
        admin.client.get(f"/api/v1/courses/{published['courseId']}/reviews"),
        403,
        "FORBIDDEN",
    )


def test_review_write_requires_csrf_and_validates_length(actors: Any, db: Session) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_published(db)
    path = f"/api/v1/courses/{seeded['courseId']}/reviews"

    assert_error(
        employee.client.post(path, json={"rating": 5, "content": "无 CSRF"}),
        403,
        "CSRF_TOKEN_MISSING",
    )
    assert_error(
        employee.client.post(
            path,
            json={"rating": 6, "content": "评分越界"},
            headers=employee.headers(),
        ),
        400,
        "VALIDATION_ERROR",
    )
    assert_error(
        employee.client.post(
            path,
            json={"rating": 5, "content": "   "},
            headers=employee.headers(),
        ),
        400,
        "VALIDATION_ERROR",
    )
