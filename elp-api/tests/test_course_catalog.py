"""P0-11A 学员课程中心与详情契约测试。"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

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
    assert_no_percentage,
    assert_ok,
    build_application,
    isolated_database,
    isolated_engine,
    move_course_status,
    seed_category,
    seed_course,
    seed_course_learning_record,
    seed_curriculum,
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


def seed_published(
    db: Session,
    *,
    lecturer: str = LECTURER_A,
    title: str = "已发布课程",
    sensitivity: str = "NORMAL",
) -> dict[str, Any]:
    category_id = seed_category(db, name=f"分类-{title}")
    return {
        **seed_course(
            db,
            lecturer_id=user_id_of(db, lecturer),
            category_id=category_id,
            title=title,
            sensitivity=sensitivity,
            status="PUBLISHED",
        ),
        "categoryId": category_id,
    }


def seed_quiz(
    db: Session,
    course_id: str,
    *,
    enabled: bool = True,
    title: str = "课程测验",
    question_scores: tuple[int, ...] = (10, 15),
) -> str:
    quiz_id = str(uuid4())
    db.execute(
        text(
            "INSERT INTO quizzes (id, course_id, enabled, title, description, version)"
            " VALUES (:id, :course_id, :enabled, :title, :description, 0)"
        ),
        {
            "id": quiz_id,
            "course_id": course_id,
            "enabled": int(enabled),
            "title": title,
            "description": "课程选做测验",
        },
    )
    for sort_order, score in enumerate(question_scores, start=1):
        db.execute(
            text(
                "INSERT INTO quiz_questions"
                " (id, quiz_id, type, stem, score, sort_order, version)"
                " VALUES (:id, :quiz_id, 'SINGLE_CHOICE', :stem, :score, :sort_order, 0)"
            ),
            {
                "id": str(uuid4()),
                "quiz_id": quiz_id,
                "stem": f"题目 {sort_order}",
                "score": score,
                "sort_order": sort_order,
            },
        )
    db.commit()
    return quiz_id


def test_catalog_returns_only_published_courses_without_percentages(
    actors: Any, db: Session
) -> None:
    employee = actors.login(EMPLOYEE)
    seed_published(db, title="可见课程")
    seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=seed_category(db, name="草稿分类"),
        title="草稿课程",
        status="DRAFT",
    )

    response = employee.client.get("/api/v1/courses")
    data = assert_ok(response)
    assert data["total"] == 1
    assert [item["title"] for item in data["items"]] == ["可见课程"]
    item = data["items"][0]
    assert item["sensitivity"] == "NORMAL"
    assert item["learning"] == {
        "status": "NOT_STARTED",
        "completedVideoCount": 0,
        "totalVideoCount": 1,
        "lastLearnedAt": None,
        "nextVideoId": item["learning"]["nextVideoId"],
        "action": "START",
    }
    assert item["quizEnabled"] is False
    assert item["capabilities"]["canTakeQuiz"] is False
    assert response.headers["cache-control"] == "no-store"
    assert_no_percentage(data)


def test_catalog_requires_learner_permission(actors: Any, db: Session) -> None:
    admin = actors.login(ADMIN)
    seed_published(db)
    assert_error(admin.client.get("/api/v1/courses"), 403, "FORBIDDEN")
    assert_error(
        admin.client.get(f"/api/v1/courses/{seed_published(db, title='另一门')['courseId']}"),
        403,
        "FORBIDDEN",
    )


def test_catalog_filters_keyword_category_and_paginates(actors: Any, db: Session) -> None:
    employee = actors.login(EMPLOYEE)
    first = seed_published(db, title="Python 入门")
    second = seed_published(db, title="Python 进阶")

    filtered = assert_ok(
        employee.client.get(
            "/api/v1/courses",
            params={"keyword": "Python", "page": 1, "pageSize": 1, "sort": "latest"},
        )
    )
    assert filtered["total"] == 2
    assert filtered["totalPages"] == 2
    assert len(filtered["items"]) == 1

    by_category = assert_ok(
        employee.client.get(
            "/api/v1/courses",
            params={"categoryId": first["categoryId"]},
        )
    )
    assert by_category["total"] == 1
    assert by_category["items"][0]["id"] == first["courseId"]
    assert second["courseId"] != first["courseId"]


def test_recently_learned_sort_puts_personal_record_first(actors: Any, db: Session) -> None:
    employee = actors.login(EMPLOYEE)
    older = seed_published(db, title="较早课程")
    recent = seed_published(db, title="最近学习")
    record_id = seed_course_learning_record(
        db, user_id=employee.user_id, course_id=recent["courseId"]
    )
    db.execute(
        text(
            "UPDATE course_learning_records SET status = 'IN_PROGRESS', started_at = :now,"
            " last_learned_at = :last_learned_at WHERE id = :record_id"
        ),
        {
            "record_id": record_id,
            "now": datetime.now(UTC).replace(tzinfo=None),
            "last_learned_at": datetime.now(UTC).replace(tzinfo=None),
        },
    )
    db.commit()

    data = assert_ok(
        employee.client.get("/api/v1/courses", params={"sort": "recentlyLearned"})
    )
    assert data["items"][0]["id"] == recent["courseId"]
    assert data["items"][0]["learning"]["action"] == "CONTINUE"
    assert data["items"][1]["id"] == older["courseId"]


def test_sensitive_course_returns_disabled_assist_without_generated_content(
    actors: Any, db: Session
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_published(db, title="敏感课程", sensitivity="SENSITIVE")

    data = assert_ok(employee.client.get(f"/api/v1/courses/{seeded['courseId']}"))
    assert data["course"]["sensitivity"] == "SENSITIVE"
    assert data["learningAssist"] == {"status": "DISABLED"}
    assert "summary" not in data["learningAssist"]
    assert "predefinedQa" not in data


def test_detail_hides_nonpublished_course(actors: Any, db: Session) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=seed_category(db),
        title="非公开课程",
        status="DRAFT",
    )
    seed_quiz(db, seeded["courseId"])
    assert_error(
        employee.client.get(f"/api/v1/courses/{seeded['courseId']}"),
        404,
        "COURSE_NOT_FOUND",
    )


def test_catalog_exposes_enabled_quiz_and_take_capability(
    actors: Any, db: Session
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_published(db, title="课程中心带测验")
    seed_quiz(db, seeded["courseId"], question_scores=(10, 15))

    data = assert_ok(employee.client.get("/api/v1/courses"))
    item = next(item for item in data["items"] if item["id"] == seeded["courseId"])

    assert item["quizEnabled"] is True
    assert item["capabilities"]["canTakeQuiz"] is True
    assert_no_percentage(data)


def test_detail_returns_enabled_quiz_summary_and_take_capability(
    actors: Any, db: Session
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_published(db, title="带测验课程")
    seed_quiz(db, seeded["courseId"], question_scores=(10, 15))

    response = employee.client.get(f"/api/v1/courses/{seeded['courseId']}")
    data = assert_ok(response)
    assert data["quiz"] == {
        "enabled": True,
        "title": "课程测验",
        "questionCount": 2,
        "totalScore": 25,
    }
    assert data["viewerCapabilities"]["canTakeQuiz"] is True
    assert response.headers["cache-control"] == "no-store"
    assert_no_percentage(data)


def test_detail_hides_disabled_quiz(actors: Any, db: Session) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_published(db, title="关闭测验课程")
    seed_quiz(db, seeded["courseId"], enabled=False)

    data = assert_ok(employee.client.get(f"/api/v1/courses/{seeded['courseId']}"))
    assert data["quiz"] is None
    assert data["viewerCapabilities"]["canTakeQuiz"] is False


def test_detail_quiz_capability_requires_take_permission(
    actors: Any, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.services import course_detail

    employee = actors.login(EMPLOYEE)
    seeded = seed_published(db, title="无测验权限课程")
    seed_quiz(db, seeded["courseId"])
    original_permissions = course_detail.permissions_for_roles
    monkeypatch.setattr(
        course_detail,
        "permissions_for_roles",
        lambda roles: [
            permission for permission in original_permissions(roles) if permission != "quiz:take"
        ],
    )

    data = assert_ok(employee.client.get(f"/api/v1/courses/{seeded['courseId']}"))
    assert data["quiz"] is not None
    assert data["viewerCapabilities"]["canTakeQuiz"] is False


def test_detail_returns_only_enabled_ready_videos_and_personal_status(
    actors: Any, db: Session
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=seed_category(db, name="目录分类"),
        title="目录课程",
        with_curriculum=True,
    )
    seed_curriculum(
        db,
        course_id=seeded["courseId"],
        chapter_title="停用章节",
        chapter_sort_order=2,
        chapter_enabled=False,
    )
    move_course_status(db, course_id=seeded["courseId"], status="PUBLISHED")
    record_id = seed_course_learning_record(
        db, user_id=employee.user_id, course_id=seeded["courseId"]
    )
    seed_video_progress(
        db,
        user_id=employee.user_id,
        course_id=seeded["courseId"],
        video_id=seeded["videoId"],
        status="IN_PROGRESS",
        duration_sec=600,
        valid_watched_sec=120,
    )
    db.execute(
        text(
            "UPDATE course_learning_records SET status = 'IN_PROGRESS', started_at = :now,"
            " last_learned_at = :now WHERE id = :record_id"
        ),
        {"record_id": record_id, "now": datetime.now(UTC).replace(tzinfo=None)},
    )
    db.commit()

    response = employee.client.get(f"/api/v1/courses/{seeded['courseId']}")
    data = assert_ok(response)
    assert data["learning"]["status"] == "IN_PROGRESS"
    assert data["learning"]["action"] == "CONTINUE"
    assert len(data["chapters"]) == 1
    assert data["chapters"][0]["title"] == "第一章"
    assert data["chapters"][0]["videos"][0]["status"] == "IN_PROGRESS"
    assert data["chapters"][0]["videos"][0]["lastPositionSec"] == 0
    assert data["quiz"] is None
    assert data["viewerCapabilities"]["canTakeQuiz"] is False
    assert response.headers["cache-control"] == "no-store"
    assert_no_percentage(data)


def test_lecturer_visitor_gets_learner_view_but_owner_can_manage(
    actors: Any, db: Session
) -> None:
    owner = actors.login(LECTURER_A)
    visitor = actors.login(LECTURER_B)
    seeded = seed_published(db, lecturer=LECTURER_A)

    visitor_data = assert_ok(visitor.client.get(f"/api/v1/courses/{seeded['courseId']}"))
    owner_data = assert_ok(owner.client.get(f"/api/v1/courses/{seeded['courseId']}"))
    assert visitor_data["viewerCapabilities"]["canManageCourse"] is False
    assert owner_data["viewerCapabilities"]["canManageCourse"] is True
    assert visitor_data["viewerCapabilities"]["canLearn"] is True
    assert "canEdit" not in visitor_data["viewerCapabilities"]


def test_invalid_sort_is_rejected(actors: Any, db: Session) -> None:
    employee = actors.login(EMPLOYEE)
    seed_published(db)
    assert_error(
        employee.client.get("/api/v1/courses", params={"sort": "unsafe"}),
        400,
        "VALIDATION_ERROR",
    )
