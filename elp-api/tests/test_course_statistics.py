"""P0-18B 课程统计、学员明细与范围测试。"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timedelta

import pytest
from fastapi import FastAPI
from sqlalchemy import event, text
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
    seed_course_learning_record,
    seed_video_progress,
    user_id_of,
)
from tests.test_statistics_overview import (
    assert_error,
    assert_no_percentage,
    date_params,
    seed_statistics_data,
)

COURSES_URL = "/api/v1/management/statistics/courses"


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


def test_course_list_sorts_paginates_and_filters(db: Session, actors: ActorFactory) -> None:
    seeded = seed_statistics_data(db)
    admin = actors.login(ADMIN)
    response = admin.client.get(COURSES_URL, params={**date_params(), "sort": "learnerCount"})
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["total"] == 2 and data["totalPages"] == 1
    assert data["items"][0]["courseId"] == seeded["courseA"]
    assert data["items"][0]["learnerCount"] == 2
    page_two = admin.client.get(
        COURSES_URL,
        params={**date_params(), "page": 2, "pageSize": 1, "sort": "learnerCount"},
    )
    assert page_two.status_code == 200
    assert page_two.json()["data"]["items"][0]["courseId"] == seeded["courseB"]
    keyword = admin.client.get(COURSES_URL, params={**date_params(), "keyword": "讲师甲"})
    assert keyword.status_code == 200
    assert keyword.json()["data"]["total"] == 1
    assert_error(admin.client.get(COURSES_URL, params={"sort": "title"}), 400, "VALIDATION_ERROR")
    assert_no_percentage(data)


def test_course_detail_reuses_overview_metrics_and_distributions(
    db: Session, actors: ActorFactory
) -> None:
    seeded = seed_statistics_data(db)
    admin = actors.login(ADMIN)
    response = admin.client.get(f"{COURSES_URL}/{seeded['courseA']}", params=date_params())
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["course"]["id"] == seeded["courseA"]
    assert data["metrics"]["learnerCount"] == 2
    assert data["metrics"]["completedVideoCount"] == 1
    assert data["metrics"]["ratingCount"] == 2
    assert len(data["trends"]) == 1
    assert data["trends"][0]["learningSessionCount"] == 3
    assert data["videoStatusDistribution"] == {
        "notStartedCount": 0,
        "inProgressCount": 1,
        "completedCount": 1,
    }
    assert data["learnerStatusDistribution"] == {
        "notStartedCount": 0,
        "inProgressCount": 1,
        "completedCount": 1,
    }
    assert_no_percentage(data)


def test_in_progress_uses_cutoff_state_in_overview_rankings_and_course_list(
    db: Session, actors: ActorFactory
) -> None:
    course = seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=seed_category(db, name="截止时状态分类"),
        status="PUBLISHED",
    )
    utc_from = datetime(2026, 11, 26, 16, 0)
    utc_to = datetime(2026, 11, 27, 16, 0)
    started_at = utc_from - timedelta(days=1)
    cases = (
        (EMPLOYEE, "IN_PROGRESS", None, utc_to - timedelta(hours=1)),
        (
            LECTURER_A,
            "COMPLETED",
            utc_to - timedelta(hours=2),
            utc_to - timedelta(hours=1),
        ),
        (
            LECTURER_B,
            "COMPLETED",
            utc_to + timedelta(hours=1),
            utc_to + timedelta(hours=2),
        ),
    )
    for username, status, completed_at, last_learned_at in cases:
        user_id = user_id_of(db, username)
        if status == "COMPLETED":
            seed_video_progress(
                db,
                user_id=user_id,
                course_id=course["courseId"],
                video_id=course["videoId"],
                status="COMPLETED",
            )
        record_id = seed_course_learning_record(db, user_id=user_id, course_id=course["courseId"])
        db.execute(
            text(
                "UPDATE course_learning_records SET status=:status, started_at=:started_at,"
                " last_learned_at=:last_learned_at, completed_at=:completed_at,"
                " version=version+1 WHERE id=:id"
            ),
            {
                "id": record_id,
                "status": status,
                "started_at": started_at,
                "last_learned_at": last_learned_at,
                "completed_at": completed_at,
            },
        )
    db.commit()

    admin = actors.login(ADMIN)
    params = {"dateFrom": "2026-11-27", "dateTo": "2026-11-27"}
    overview = admin.client.get("/api/v1/management/statistics/overview", params=params)
    assert overview.status_code == 200, overview.text
    overview_data = overview.json()["data"]
    assert overview_data["metrics"]["inProgressLearnerCount"] == 2
    assert overview_data["courseRankings"][0]["inProgressLearnerCount"] == 2

    listed = admin.client.get(COURSES_URL, params=params)
    assert listed.status_code == 200, listed.text
    assert listed.json()["data"]["items"][0]["inProgressLearnerCount"] == 2

    detail = admin.client.get(f"{COURSES_URL}/{course['courseId']}", params=params)
    assert detail.status_code == 200, detail.text
    assert detail.json()["data"]["learnerStatusDistribution"] == {
        "notStartedCount": 0,
        "inProgressCount": 2,
        "completedCount": 1,
    }


def test_learners_return_counts_times_and_support_filters(
    db: Session, actors: ActorFactory
) -> None:
    seeded = seed_statistics_data(db)
    admin = actors.login(ADMIN)
    url = f"{COURSES_URL}/{seeded['courseA']}/learners"
    response = admin.client.get(url)
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["total"] == 2
    by_status = {item["status"]: item for item in data["items"]}
    assert by_status["IN_PROGRESS"]["completedVideoCount"] == 0
    assert by_status["IN_PROGRESS"]["totalVideoCount"] == 1
    assert by_status["COMPLETED"]["completedVideoCount"] == 1
    assert by_status["COMPLETED"]["completedAt"] is not None
    for item in data["items"]:
        for field in ("lastLearnedAt", "startedAt", "completedAt"):
            value = item[field]
            assert value is None or value.endswith("Z")
    completed = admin.client.get(url, params={"status": "COMPLETED"})
    assert completed.status_code == 200
    assert completed.json()["data"]["total"] == 1
    keyword = admin.client.get(url, params={"keyword": "course-employee"})
    assert keyword.status_code == 200
    assert keyword.json()["data"]["total"] == 1
    assert keyword.json()["data"]["items"][0]["status"] == "IN_PROGRESS"
    assert_no_percentage(data)


def test_lecturer_scope_hides_other_courses_and_denies_employees(
    db: Session, actors: ActorFactory
) -> None:
    seeded = seed_statistics_data(db)
    lecturer_a = actors.login(LECTURER_A)
    lecturer_b = actors.login(LECTURER_B)
    employee = actors.login(EMPLOYEE)
    own = lecturer_a.client.get(COURSES_URL, params=date_params())
    assert own.status_code == 200
    assert {item["courseId"] for item in own.json()["data"]["items"]} == {seeded["courseA"]}
    assert_error(
        lecturer_b.client.get(f"{COURSES_URL}/{seeded['courseA']}"),
        404,
        "COURSE_NOT_FOUND",
    )
    assert_error(
        lecturer_b.client.get(f"{COURSES_URL}/{seeded['courseA']}/learners"),
        404,
        "COURSE_NOT_FOUND",
    )
    assert_error(employee.client.get(COURSES_URL), 403, "FORBIDDEN")
    assert_error(
        employee.client.get(f"{COURSES_URL}/{seeded['courseA']}/learners"),
        403,
        "FORBIDDEN",
    )


def test_course_statistics_use_bounded_query_counts(
    db: Session, actors: ActorFactory, engine: Engine
) -> None:
    seeded = seed_statistics_data(db)
    admin = actors.login(ADMIN)
    statements: list[str] = []

    def capture(_conn, _cursor, statement, _parameters, _context, _executemany):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", capture)
    try:
        listed = admin.client.get(COURSES_URL, params=date_params())
        detail = admin.client.get(f"{COURSES_URL}/{seeded['courseA']}", params=date_params())
        learners = admin.client.get(f"{COURSES_URL}/{seeded['courseA']}/learners")
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    assert listed.status_code == 200, listed.text
    assert detail.status_code == 200, detail.text
    assert learners.status_code == 200, learners.text
    assert len([statement for statement in statements if "FROM scoped_courses" in statement]) <= 14
