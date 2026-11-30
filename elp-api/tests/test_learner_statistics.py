"""P1-07 单学员跨课程统计明细测试。"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from tests.test_courses_support import (
    ADMIN,
    EMPLOYEE,
    LECTURER_A,
    LECTURER_B,
    ActorFactory,
    actor_factory,
    build_application,
    isolated_database,
    isolated_engine,
    seed_category,
    seed_course,
    user_id_of,
)
from tests.test_statistics_overview import (
    assert_error,
    assert_no_percentage,
    date_params,
    seed_statistics_data,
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


def test_admin_sees_learner_course_counts_without_percentages(
    db: Session, actors: ActorFactory
) -> None:
    seeded = seed_statistics_data(db)
    admin = actors.login(ADMIN)
    response = admin.client.get(
        f"/api/v1/management/statistics/learners/{user_id_of(db, EMPLOYEE)}",
        params=date_params(),
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["scope"] == "ALL_COURSES"
    assert data["total"] == 1
    record = data["items"][0]
    assert record["courseId"] == seeded["courseA"]
    assert record["status"] == "IN_PROGRESS"
    assert record["completedVideoCount"] == 0
    assert record["totalVideoCount"] == 1
    assert_no_percentage(data)


def test_lecturer_scope_and_missing_common_course(db: Session, actors: ActorFactory) -> None:
    seed_statistics_data(db)
    learner_id = user_id_of(db, EMPLOYEE)
    own = actors.login(LECTURER_A).client.get(
        f"/api/v1/management/statistics/learners/{learner_id}"
    )
    assert own.status_code == 200
    assert own.json()["data"]["scope"] == "OWN_COURSES"
    assert_error(
        actors.login(LECTURER_B).client.get(f"/api/v1/management/statistics/learners/{learner_id}"),
        404,
        "NOT_FOUND",
    )
    assert_error(
        actors.login(EMPLOYEE).client.get(f"/api/v1/management/statistics/learners/{learner_id}"),
        403,
        "FORBIDDEN",
    )


def test_lecturer_course_filter_returns_empty_after_common_course_check(
    db: Session, actors: ActorFactory
) -> None:
    seeded = seed_statistics_data(db)
    empty_course = seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=seed_category(db, name="讲师甲无记录课程"),
        status="PUBLISHED",
    )
    response = actors.login(LECTURER_A).client.get(
        f"/api/v1/management/statistics/learners/{user_id_of(db, EMPLOYEE)}",
        params={"courseId": empty_course["courseId"]},
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["items"] == []
    assert data["total"] == 0
    assert data["totalPages"] == 0
    assert seeded["courseA"] != empty_course["courseId"]


def test_learner_detail_filters_and_pagination(db: Session, actors: ActorFactory) -> None:
    seeded = seed_statistics_data(db)
    admin = actors.login(ADMIN)
    url = f"/api/v1/management/statistics/learners/{user_id_of(db, EMPLOYEE)}"
    filtered = admin.client.get(
        url,
        params={"courseId": seeded["courseB"], "status": "COMPLETED", "pageSize": 1},
    )
    assert filtered.status_code == 200, filtered.text
    assert filtered.json()["data"]["items"] == []
    assert filtered.json()["data"]["total"] == 0
    assert_error(
        actors.login(LECTURER_A).client.get(url, params={"courseId": seeded["courseB"]}),
        404,
        "COURSE_NOT_FOUND",
    )
    assert_error(
        admin.client.get(url, params={"courseId": "missing-course"}),
        404,
        "COURSE_NOT_FOUND",
    )
    page_two = admin.client.get(url, params={"page": 2, "pageSize": 1})
    assert page_two.status_code == 200
    assert page_two.json()["data"]["items"] == []
    assert_error(
        admin.client.get(url, params={"dateFrom": "2026-11-02", "dateTo": "2026-11-01"}),
        400,
        "VALIDATION_ERROR",
    )
