"""P0-11B 学习工作台与我的学习契约测试。"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from tests.test_courses_support import (
    ADMIN,
    EMPLOYEE,
    LECTURER_A,
    ActorFactory,
    actor_factory,
    assert_error,
    assert_no_percentage,
    assert_ok,
    build_application,
    isolated_database,
    isolated_engine,
    seed_category,
    seed_course,
    seed_course_learning_record,
    seed_video_progress,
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


def seed_started_course(
    db: Session,
    *,
    user_id: str,
    title: str,
    completed: bool = False,
    last_learned_at: datetime | None = None,
) -> dict[str, Any]:
    category_id = seed_category(db, name=f"分类-{title}")
    seeded = seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=category_id,
        title=title,
        status="PUBLISHED",
    )
    record_id = seed_course_learning_record(db, user_id=user_id, course_id=seeded["courseId"])
    now = (last_learned_at or datetime.now(UTC)).replace(tzinfo=None)
    if completed:
        seed_video_progress(
            db,
            user_id=user_id,
            course_id=seeded["courseId"],
            video_id=seeded["videoId"],
            status="COMPLETED",
        )
        db.execute(
            text(
                "UPDATE course_learning_records SET status = 'COMPLETED', started_at = :started,"
                " last_learned_at = :learned, completed_at = :completed WHERE id = :record_id"
            ),
            {
                "record_id": record_id,
                "started": now - timedelta(hours=1),
                "learned": now,
                "completed": now,
            },
        )
    else:
        seed_video_progress(
            db,
            user_id=user_id,
            course_id=seeded["courseId"],
            video_id=seeded["videoId"],
            status="IN_PROGRESS",
            valid_watched_sec=183,
        )
        db.execute(
            text("UPDATE video_progress SET position_sec = 183 WHERE video_id = :video_id"),
            {"video_id": seeded["videoId"]},
        )
        db.execute(
            text(
                "UPDATE course_learning_records SET status = 'IN_PROGRESS', started_at = :started,"
                " last_learned_at = :learned WHERE id = :record_id"
            ),
            {"record_id": record_id, "started": now - timedelta(hours=1), "learned": now},
        )
    db.commit()
    return {**seeded, "categoryId": category_id}


def test_dashboard_empty_state(actors: Any, db: Session) -> None:
    employee = actors.login(EMPLOYEE)
    response = employee.client.get("/api/v1/me/learning/dashboard")
    data = assert_ok(response)
    assert data["user"] == {"displayName": "示例 course-employee"}
    assert data["summary"] == {
        "learningCourseCount": 0,
        "completedCourseCount": 0,
        "completedVideoCount": 0,
    }
    assert data["continueLearning"] is None
    assert data["recentCourses"] == []
    assert response.headers["cache-control"] == "no-store"
    assert_no_percentage(data)


def test_dashboard_continues_recent_course_and_orders_recent_list(
    actors: Any, db: Session
) -> None:
    employee = actors.login(EMPLOYEE)
    now = datetime.now(UTC)
    seed_started_course(
        db,
        user_id=employee.user_id,
        title="较早课程",
        last_learned_at=now - timedelta(hours=2),
    )
    recent = seed_started_course(
        db,
        user_id=employee.user_id,
        title="最近课程",
        last_learned_at=now,
    )

    data = assert_ok(employee.client.get("/api/v1/me/learning/dashboard"))
    assert data["summary"]["learningCourseCount"] == 2
    assert data["continueLearning"]["courseId"] == recent["courseId"]
    assert data["continueLearning"]["videoId"] == recent["videoId"]
    assert data["continueLearning"]["lastPositionSec"] == 183
    assert data["continueLearning"]["action"] == "CONTINUE"
    assert [item["courseId"] for item in data["recentCourses"]] == [
        recent["courseId"],
        data["recentCourses"][1]["courseId"],
    ]
    assert data["recentCourses"][0]["lastLearnedAt"].endswith("Z")
    assert_no_percentage(data)


def test_dashboard_uses_review_action_when_all_courses_are_completed(
    actors: Any, db: Session
) -> None:
    employee = actors.login(EMPLOYEE)
    completed = seed_started_course(
        db,
        user_id=employee.user_id,
        title="已完成课程",
        completed=True,
    )

    data = assert_ok(employee.client.get("/api/v1/me/learning/dashboard"))
    assert data["summary"]["completedCourseCount"] == 1
    assert data["summary"]["completedVideoCount"] == 1
    assert data["continueLearning"]["courseId"] == completed["courseId"]
    assert data["continueLearning"]["action"] == "REVIEW"


def test_my_learning_tabs_filters_pagination_and_user_isolation(
    actors: Any, db: Session
) -> None:
    employee = actors.login(EMPLOYEE)
    now = datetime.now(UTC)
    learning_old = seed_started_course(
        db,
        user_id=employee.user_id,
        title="较早学习中课程",
        last_learned_at=now - timedelta(hours=2),
    )
    learning = seed_started_course(
        db,
        user_id=employee.user_id,
        title="学习中课程",
        last_learned_at=now,
    )
    completed = seed_started_course(
        db, user_id=employee.user_id, title="已完成课程", completed=True
    )
    seed_started_course(db, user_id=user_id_of(db, LECTURER_A), title="他人课程")

    learning_data = assert_ok(
        employee.client.get("/api/v1/me/learning/courses", params={"tab": "learning"})
    )
    assert learning_data["total"] == 2
    assert learning_data["items"][0]["courseId"] == learning["courseId"]
    assert learning_data["items"][0]["category"]["id"] == learning["categoryId"]
    assert learning_data["items"][0]["category"]["name"] == "分类-学习中课程"

    asc_data = assert_ok(
        employee.client.get(
            "/api/v1/me/learning/courses", params={"tab": "learning", "sort": "recent_asc"}
        )
    )
    desc_data = assert_ok(
        employee.client.get(
            "/api/v1/me/learning/courses", params={"tab": "learning", "sort": "recent_desc"}
        )
    )
    assert [i["courseId"] for i in asc_data["items"]] == [
        learning_old["courseId"],
        learning["courseId"],
    ]
    assert [i["courseId"] for i in desc_data["items"]] == [
        learning["courseId"],
        learning_old["courseId"],
    ]

    completed_data = assert_ok(
        employee.client.get("/api/v1/me/learning/courses", params={"tab": "completed"})
    )
    assert completed_data["total"] == 1
    assert completed_data["items"][0]["courseId"] == completed["courseId"]
    assert completed_data["items"][0]["action"] == "REVIEW"

    filtered = assert_ok(
        employee.client.get(
            "/api/v1/me/learning/courses",
            params={"keyword": "学习中", "categoryId": learning["categoryId"], "pageSize": 1},
        )
    )
    assert filtered["total"] == 1
    assert filtered["items"][0]["courseId"] == learning["courseId"]
    assert_no_percentage(filtered)


def test_offline_courses_are_hidden_from_learning_views(actors: Any, db: Session) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_started_course(db, user_id=employee.user_id, title="下架课程")
    db.execute(
        text("UPDATE courses SET status = 'OFFLINE' WHERE id = :course_id"),
        {"course_id": seeded["courseId"]},
    )
    db.commit()

    dashboard = assert_ok(employee.client.get("/api/v1/me/learning/dashboard"))
    assert dashboard["continueLearning"] is None
    assert dashboard["recentCourses"] == []
    listing = assert_ok(employee.client.get("/api/v1/me/learning/courses"))
    assert listing["total"] == 0


def test_learning_endpoints_require_learner_permission(actors: Any) -> None:
    admin = actors.login(ADMIN)
    assert_error(admin.client.get("/api/v1/me/learning/dashboard"), 403, "FORBIDDEN")
    assert_error(admin.client.get("/api/v1/me/learning/courses"), 403, "FORBIDDEN")
