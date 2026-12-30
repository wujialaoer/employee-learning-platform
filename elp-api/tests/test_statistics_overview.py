"""P0-18A 统计范围、对账、时区与查询次数测试。"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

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
    seed_comment,
    seed_course,
    seed_course_learning_record,
    seed_rating,
    seed_video_progress,
    user_id_of,
)

OVERVIEW_URL = "/api/v1/management/statistics/overview"
DASHBOARD_URL = "/api/v1/admin/dashboard"
SHANGHAI = ZoneInfo("Asia/Shanghai")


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


def seed_historical_session(db: Session, *, user_id: str, course_id: str, video_id: str) -> None:
    started = datetime.now(SHANGHAI).replace(
        hour=12, minute=0, second=0, microsecond=0
    ).astimezone(UTC).replace(tzinfo=None)
    db.execute(
        text(
            "INSERT INTO learning_sessions (id,user_id,course_id,session_key,current_video_id,"
            " status,started_at,last_activity_at,expires_at)"
            " VALUES (:id,:user_id,:course_id,:session_key,:video_id,'EXPIRED',"
            " :started,:started,:expires)"
        ),
        {
            "id": str(uuid4()),
            "user_id": user_id,
            "course_id": course_id,
            "session_key": str(uuid4()),
            "video_id": video_id,
            "started": started,
            "expires": started + timedelta(minutes=30),
        },
    )
    db.commit()


def seed_rated_review(
    db: Session, *, course_id: str, user_id: str, rating: int
) -> None:
    seed_rating(db, course_id=course_id, user_id=user_id, rating=rating)


def seed_statistics_data(db: Session) -> dict[str, str]:
    category = seed_category(db, name="统计分类")
    course_a = seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=category,
        title="讲师甲课程",
        status="PUBLISHED",
    )
    course_b = seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_B),
        category_id=category,
        title="讲师乙课程",
        status="PUBLISHED",
    )
    employee = user_id_of(db, EMPLOYEE)
    lecturer_b = user_id_of(db, LECTURER_B)
    seed_historical_session(
        db, user_id=employee, course_id=course_a["courseId"], video_id=course_a["videoId"]
    )
    seed_historical_session(
        db, user_id=employee, course_id=course_a["courseId"], video_id=course_a["videoId"]
    )
    seed_historical_session(
        db, user_id=lecturer_b, course_id=course_a["courseId"], video_id=course_a["videoId"]
    )
    seed_video_progress(
        db,
        user_id=employee,
        course_id=course_a["courseId"],
        video_id=course_a["videoId"],
        status="IN_PROGRESS",
        valid_watched_sec=60,
    )
    employee_record = seed_course_learning_record(
        db, user_id=employee, course_id=course_a["courseId"]
    )
    db.execute(
        text(
            "UPDATE course_learning_records SET status='IN_PROGRESS', started_at=UTC_TIMESTAMP(6),"
            " last_learned_at=UTC_TIMESTAMP(6), version=version+1 WHERE id=:id"
        ),
        {"id": employee_record},
    )
    db.commit()
    seed_video_progress(
        db,
        user_id=lecturer_b,
        course_id=course_a["courseId"],
        video_id=course_a["videoId"],
        status="COMPLETED",
    )
    lecturer_record = seed_course_learning_record(
        db, user_id=lecturer_b, course_id=course_a["courseId"]
    )
    db.execute(
        text(
            "UPDATE course_learning_records SET status='COMPLETED', started_at=UTC_TIMESTAMP(6),"
            " completed_at=UTC_TIMESTAMP(6), last_learned_at=UTC_TIMESTAMP(6), version=version+1"
            " WHERE id=:id"
        ),
        {"id": lecturer_record},
    )
    db.commit()
    seed_rated_review(db, course_id=course_a["courseId"], user_id=employee, rating=10)
    seed_rated_review(db, course_id=course_a["courseId"], user_id=lecturer_b, rating=2)
    seed_comment(db, course_id=course_a["courseId"], user_id=employee)
    seed_comment(db, course_id=course_a["courseId"], user_id=lecturer_b)
    seed_comment(
        db,
        course_id=course_a["courseId"],
        user_id=lecturer_b,
        moderation_status="HIDDEN",
    )
    seed_rated_review(db, course_id=course_b["courseId"], user_id=employee, rating=8)
    return {"courseA": course_a["courseId"], "courseB": course_b["courseId"], "category": category}


def date_params() -> dict[str, str]:
    today = datetime.now(SHANGHAI).date()
    return {"dateFrom": today.isoformat(), "dateTo": today.isoformat()}


def assert_error(response, status: int, code: str) -> None:
    assert response.status_code == status, response.text
    assert response.json()["code"] == code


def assert_no_percentage(value) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            assert "percent" not in key.lower() and "completionrate" not in key.lower()
            assert_no_percentage(child)
    elif isinstance(value, list):
        for child in value:
            assert_no_percentage(child)


def test_overview_reconciles_learning_completion_and_visible_reviews(
    db: Session, actors: ActorFactory
) -> None:
    seed_statistics_data(db)
    admin = actors.login(ADMIN)
    response = admin.client.get(OVERVIEW_URL, params=date_params())
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["scope"] == "ALL_COURSES"
    # 1222 口径：lecturer_b 在 courseA 有 HIDDEN 根评论，其评分（2 分）不计入公开统计；
    # 有效评分为 employee@courseA (10) + employee@courseB (8) => ratingCount=2, averageRating=9.0。
    assert data["metrics"] == {
        "learnerCount": 2,
        "learningSessionCount": 3,
        "inProgressLearnerCount": 1,
        "completedLearnerCount": 1,
        "completedVideoCount": 1,
        "ratingCount": 2,
        "averageRating": 9.0,
    }
    assert data["learningStatusDistribution"] == {
        "notStartedCount": 0,
        "inProgressCount": 1,
        "completedCount": 1,
    }
    assert data["commentSummary"] == {"visibleCount": 2, "hiddenCount": 1}
    assert "courseRankings" not in data
    assert "completedCourseComparison" not in data
    assert_no_percentage(data)


def test_lecturer_scope_is_forced_and_employees_are_denied(
    db: Session, actors: ActorFactory
) -> None:
    seed_statistics_data(db)
    lecturer_a = actors.login(LECTURER_A)
    lecturer_b = actors.login(LECTURER_B)
    employee = actors.login(EMPLOYEE)
    own = lecturer_a.client.get(OVERVIEW_URL, params=date_params())
    assert own.status_code == 200, own.text
    assert own.json()["data"]["scope"] == "OWN_COURSES"
    assert own.json()["data"]["metrics"]["ratingCount"] == 1
    assert own.json()["data"]["metrics"]["averageRating"] == 10.0
    ignored = lecturer_b.client.get(
        OVERVIEW_URL,
        params={**date_params(), "lecturerId": user_id_of(db, LECTURER_A)},
    )
    assert ignored.status_code == 200
    assert ignored.json()["data"]["metrics"]["learnerCount"] == 0
    assert ignored.json()["data"]["metrics"]["ratingCount"] == 1
    assert ignored.json()["data"]["metrics"]["averageRating"] == 8.0
    assert_error(employee.client.get(OVERVIEW_URL, params=date_params()), 403, "FORBIDDEN")
    assert_error(lecturer_a.client.get(DASHBOARD_URL), 403, "FORBIDDEN")


def test_admin_dashboard_reconciles_summary_and_status_distribution(
    db: Session, actors: ActorFactory
) -> None:
    seed_statistics_data(db)
    admin = actors.login(ADMIN)
    dashboard = admin.client.get(DASHBOARD_URL)
    assert dashboard.status_code == 200, dashboard.text
    data = dashboard.json()["data"]
    assert data["summary"] == {
        "pendingReviewCount": 0,
        "courseCount": 2,
        "publishedCourseCount": 2,
        "learnerCount": 2,
        "pendingModerationCount": 1,
    }
    assert data["learningStatusDistribution"] == {
        "notStartedCount": 0,
        "inProgressCount": 1,
        "completedCount": 1,
    }
    assert isinstance(data["recentAuditRecords"], list)
    assert_no_percentage(data)


def test_shanghai_midnight_is_counted_on_the_local_date(db: Session, actors: ActorFactory) -> None:
    course = seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=seed_category(db, name="时区分类"),
        status="PUBLISHED",
    )
    local_day = datetime(2026, 11, 27, tzinfo=SHANGHAI)
    utc_start = local_day.astimezone(UTC).replace(tzinfo=None)
    session_id = str(uuid4())
    db.execute(
        text(
            "INSERT INTO learning_sessions (id,user_id,course_id,session_key,current_video_id,"
            " status,started_at,last_activity_at,expires_at)"
            " VALUES (:id,:user_id,:course_id,:session_key,:video_id,'EXPIRED',"
            " :started,:started,:expires)"
        ),
        {
            "id": session_id,
            "user_id": user_id_of(db, EMPLOYEE),
            "course_id": course["courseId"],
            "session_key": str(uuid4()),
            "video_id": course["videoId"],
            "started": utc_start,
            "expires": utc_start + timedelta(hours=1),
        },
    )
    db.commit()
    admin = actors.login(ADMIN)
    local = admin.client.get(
        OVERVIEW_URL, params={"dateFrom": "2026-11-27", "dateTo": "2026-11-27"}
    )
    assert local.status_code == 200, local.text
    assert local.json()["data"]["metrics"]["learningSessionCount"] == 1
    utc_day = admin.client.get(
        OVERVIEW_URL, params={"dateFrom": "2026-11-26", "dateTo": "2026-11-26"}
    )
    assert utc_day.status_code == 200
    assert utc_day.json()["data"]["metrics"]["learningSessionCount"] == 0


def test_average_rating_uses_half_up_for_overview_and_rankings(
    db: Session, actors: ActorFactory
) -> None:
    course = seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=seed_category(db, name="舍入分类"),
        status="PUBLISHED",
    )
    for username, rating in (
        (EMPLOYEE, 8),
        (LECTURER_A, 8),
        (LECTURER_B, 8),
        (ADMIN, 9),
    ):
        seed_rated_review(
            db,
            course_id=course["courseId"],
            user_id=user_id_of(db, username),
            rating=rating,
        )

    response = actors.login(ADMIN).client.get(OVERVIEW_URL, params=date_params())
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["metrics"]["averageRating"] == 8.3


def test_overview_uses_bounded_query_count_and_validates_range(
    db: Session, actors: ActorFactory, engine: Engine
) -> None:
    seed_statistics_data(db)
    admin = actors.login(ADMIN)
    statements: list[str] = []

    def capture(_conn, _cursor, statement, _parameters, _context, _executemany):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", capture)
    try:
        response = admin.client.get(OVERVIEW_URL, params=date_params())
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    assert response.status_code == 200, response.text
    statistical_queries = [
        statement for statement in statements if "WITH scoped_courses" in statement
    ]
    assert 1 <= len(statistical_queries) <= 8
    assert_error(
        admin.client.get(
            OVERVIEW_URL,
            params={"dateFrom": "2025-01-01", "dateTo": "2026-01-02"},
        ),
        400,
        "VALIDATION_ERROR",
    )
    all_range = admin.client.get(OVERVIEW_URL, params={"range": "all"})
    assert all_range.status_code == 200, all_range.text
    assert all_range.json()["data"]["dateRange"]["from"] is None
    assert all_range.json()["data"]["metrics"]["learningSessionCount"] == 3
