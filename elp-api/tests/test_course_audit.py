"""P0-09B 课程审核状态机、幂等、资源隐藏与审计约束测试。"""

from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from typing import Any
from uuid import uuid4

import pytest
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session, sessionmaker

from app.api.v1 import admin_course_status, course_audits
from app.schemas.course_readiness import CourseReadinessResult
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
    seed_curriculum,
    seed_video_progress,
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
    app = build_application(database)
    app.include_router(course_audits.router, prefix="/api/v1")
    app.include_router(admin_course_status.router, prefix="/api/v1")
    return app


@pytest.fixture
def actors(application: FastAPI) -> Iterator[ActorFactory]:
    with actor_factory(application) as factory:
        yield factory


def seed_audit_course(
    db: Session,
    *,
    status: str = "DRAFT",
    lecturer: str = LECTURER_A,
    curriculum: bool = True,
    video_status: str = "READY",
) -> dict[str, Any]:
    seeded = seed_course(
        db,
        lecturer_id=user_id_of(db, lecturer),
        category_id=seed_category(db, name=f"审核分类-{uuid4()}"),
        status=status,
        with_curriculum=curriculum,
        video_status=video_status,
    )
    db.execute(
        text("UPDATE courses SET cover_status='PLACEHOLDER' WHERE id=:course_id"),
        {"course_id": seeded["courseId"]},
    )
    db.commit()
    seeded["version"] = course_version(db, seeded["courseId"])
    return seeded


def course_version(db: Session, course_id: str) -> int:
    return int(
        db.execute(text("SELECT version FROM courses WHERE id=:id"), {"id": course_id}).scalar_one()
    )


def submit_url(course_id: str) -> str:
    return f"/api/v1/management/courses/{course_id}/submit"


def chapter_url(course_id: str, chapter_id: str) -> str:
    return f"/api/v1/management/courses/{course_id}/chapters/{chapter_id}"


def decision_url(course_id: str) -> str:
    return f"/api/v1/admin/courses/{course_id}/audit/decision"


def status_url(course_id: str) -> str:
    return f"/api/v1/admin/courses/{course_id}/status"


def assert_error(response: Any, status: int, code: str) -> dict[str, Any]:
    assert response.status_code == status, response.text
    body = response.json()
    assert body["code"] == code
    return body


def test_submit_approve_publish_and_replay_first_snapshot(
    db: Session, actors: ActorFactory
) -> None:
    lecturer = actors.login(LECTURER_A)
    admin = actors.login(ADMIN)
    employee = actors.login(EMPLOYEE)
    seeded = seed_audit_course(db)
    course_id = seeded["courseId"]
    version = seeded["version"]
    key = str(uuid4())
    payload = {"version": version}

    submitted = lecturer.client.post(
        submit_url(course_id), json=payload, headers=lecturer.headers({"Idempotency-Key": key})
    )
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["data"]["status"] == "PENDING_REVIEW"
    replay = lecturer.client.post(
        submit_url(course_id), json=payload, headers=lecturer.headers({"Idempotency-Key": key})
    )
    assert replay.json()["data"] == submitted.json()["data"]

    approved = admin.client.post(
        decision_url(course_id),
        json={"action": "APPROVE", "version": version},
        headers=admin.headers({"Idempotency-Key": str(uuid4())}),
    )
    assert approved.status_code == 200, approved.text
    data = approved.json()["data"]
    assert data["status"] == "PUBLISHED"
    assert data["version"] == version
    assert employee.client.get(f"/api/v1/courses/{course_id}").status_code == 200
    assert table_count(db, "course_audit_records") == 2
    assert table_count(db, "operation_logs") == 2
    row = db.execute(
        text("SELECT approved_version FROM courses WHERE id=:id"), {"id": course_id}
    ).scalar_one()
    assert int(row) == version


def test_submit_requires_idempotency_and_rejects_conflicting_replay(
    db: Session, actors: ActorFactory
) -> None:
    lecturer = actors.login(LECTURER_A)
    seeded = seed_audit_course(db)
    url = submit_url(seeded["courseId"])
    assert_error(
        lecturer.client.post(url, json={"version": seeded["version"]}, headers=lecturer.headers()),
        400,
        "INVALID_REQUEST",
    )
    key = str(uuid4())
    first = lecturer.client.post(
        url, json={"version": seeded["version"]}, headers=lecturer.headers({"Idempotency-Key": key})
    )
    assert first.status_code == 200
    assert_error(
        lecturer.client.post(
            url,
            json={"version": seeded["version"] + 1},
            headers=lecturer.headers({"Idempotency-Key": key}),
        ),
        409,
        "IDEMPOTENCY_CONFLICT",
    )
    assert table_count(db, "course_audit_records") == 1


@pytest.mark.parametrize("video_status", ["UPLOADING", "PROCESSING", "FAILED"])
def test_submit_rejects_unready_enabled_video(
    db: Session, actors: ActorFactory, video_status: str
) -> None:
    lecturer = actors.login(LECTURER_A)
    seeded = seed_audit_course(db, video_status=video_status)
    response = lecturer.client.post(
        submit_url(seeded["courseId"]),
        json={"version": seeded["version"]},
        headers=lecturer.headers({"Idempotency-Key": str(uuid4())}),
    )
    body = assert_error(response, 422, "COURSE_NOT_READY")
    codes = {issue["code"] for issue in body["data"]["issues"]}
    assert ("VIDEO_PROCESSING" if video_status != "FAILED" else "VIDEO_FAILED") in codes
    assert table_count(db, "course_audit_records") == 0


def test_disabled_chapter_processing_video_does_not_block_submit(
    db: Session, actors: ActorFactory
) -> None:
    lecturer = actors.login(LECTURER_A)
    seeded = seed_audit_course(db)
    seed_curriculum(
        db,
        course_id=seeded["courseId"],
        chapter_title="停用章节",
        chapter_sort_order=2,
        chapter_enabled=False,
        video_status="PROCESSING",
    )

    response = lecturer.client.post(
        submit_url(seeded["courseId"]),
        json={"version": course_version(db, seeded["courseId"])},
        headers=lecturer.headers({"Idempotency-Key": str(uuid4())}),
    )
    assert response.status_code == 200, response.text
    assert response.json()["data"]["status"] == "PENDING_REVIEW"


def test_disabling_cover_source_chapter_allows_structured_readiness_error(
    db: Session, actors: ActorFactory
) -> None:
    lecturer = actors.login(LECTURER_A)
    seeded = seed_audit_course(db)
    course_id = seeded["courseId"]
    db.execute(
        text(
            "UPDATE courses SET source_video_id = :video_id, cover_status = 'READY',"
            " cover_object_key = 'covers/test.jpg' WHERE id = :course_id"
        ),
        {"video_id": seeded["videoId"], "course_id": course_id},
    )
    db.commit()

    disabled = lecturer.client.patch(
        chapter_url(course_id, seeded["chapterId"]),
        json={"enabled": False, "version": 0},
        headers=lecturer.headers(),
    )
    assert disabled.status_code == 200, disabled.text
    response = lecturer.client.post(
        submit_url(course_id),
        json={"version": course_version(db, course_id)},
        headers=lecturer.headers({"Idempotency-Key": str(uuid4())}),
    )
    body = assert_error(response, 422, "COURSE_NOT_READY")
    codes = {issue["code"] for issue in body["data"]["issues"]}
    assert "NO_ENABLED_CHAPTERS" in codes
    assert "COVER_SOURCE_NOT_READY" not in codes
    status = db.execute(
        text("SELECT status FROM courses WHERE id=:id"), {"id": course_id}
    ).scalar_one()
    assert status == "DRAFT"


def test_submit_rejects_disabled_category_with_structured_issue(
    db: Session, actors: ActorFactory
) -> None:
    lecturer = actors.login(LECTURER_A)
    seeded = seed_audit_course(db)
    category_id = db.execute(
        text("SELECT category_id FROM courses WHERE id=:id"), {"id": seeded["courseId"]}
    ).scalar_one()
    db.execute(
        text("UPDATE course_categories SET enabled=0, version=version+1 WHERE id=:id"),
        {"id": category_id},
    )
    db.commit()

    response = lecturer.client.post(
        submit_url(seeded["courseId"]),
        json={"version": seeded["version"]},
        headers=lecturer.headers({"Idempotency-Key": str(uuid4())}),
    )
    body = assert_error(response, 422, "COURSE_NOT_READY")
    assert {issue["code"] for issue in body["data"]["issues"]} == {"COURSE_CATEGORY_DISABLED"}
    status = db.execute(
        text("SELECT status FROM courses WHERE id=:id"), {"id": seeded["courseId"]}
    ).scalar_one()
    assert status == "DRAFT"


def test_submit_category_lock_uses_current_read_after_concurrent_disable(
    db: Session,
    database: sessionmaker[Session],
    actors: ActorFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lecturer = actors.login(LECTURER_A)
    seeded = seed_audit_course(db)
    category_id = db.execute(
        text("SELECT category_id FROM courses WHERE id=:id"), {"id": seeded["courseId"]}
    ).scalar_one()
    entered = Event()
    release = Event()
    from app.services import course_audit as course_audit_service

    original_require_ready = course_audit_service._require_ready

    def synchronized_require_ready(session: Session, course: Any) -> None:
        entered.set()
        assert release.wait(timeout=10)
        original_require_ready(session, course)

    monkeypatch.setattr(course_audit_service, "_require_ready", synchronized_require_ready)

    with database() as locker:
        locker.execute(
            text("SELECT id FROM course_categories WHERE id=:id FOR UPDATE"),
            {"id": category_id},
        )
        locker.execute(
            text("UPDATE course_categories SET enabled=0, version=version+1 WHERE id=:id"),
            {"id": category_id},
        )
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(
                lecturer.client.post,
                submit_url(seeded["courseId"]),
                json={"version": seeded["version"]},
                headers=lecturer.headers({"Idempotency-Key": str(uuid4())}),
            )
            assert entered.wait(timeout=10)
            locker.commit()
            release.set()
            response = future.result(timeout=20)

    body = assert_error(response, 422, "COURSE_NOT_READY")
    assert {issue["code"] for issue in body["data"]["issues"]} == {"COURSE_CATEGORY_DISABLED"}
    status = db.execute(
        text("SELECT status FROM courses WHERE id=:id"), {"id": seeded["courseId"]}
    ).scalar_one()
    assert status == "DRAFT"


def test_empty_course_and_pending_cover_are_not_ready(db: Session, actors: ActorFactory) -> None:
    lecturer = actors.login(LECTURER_A)
    seeded = seed_audit_course(db, curriculum=False)
    db.execute(
        text("UPDATE courses SET cover_status='PENDING' WHERE id=:id"), {"id": seeded["courseId"]}
    )
    db.commit()
    response = lecturer.client.post(
        submit_url(seeded["courseId"]),
        json={"version": seeded["version"]},
        headers=lecturer.headers({"Idempotency-Key": str(uuid4())}),
    )
    body = assert_error(response, 422, "COURSE_NOT_READY")
    codes = {issue["code"] for issue in body["data"]["issues"]}
    assert {"NO_ENABLED_CHAPTERS", "COURSE_COVER_PENDING"} <= codes


def test_failed_learning_assistance_does_not_block_review(
    db: Session, actors: ActorFactory
) -> None:
    lecturer = actors.login(LECTURER_A)
    admin = actors.login(ADMIN)
    seeded = seed_audit_course(db)
    db.execute(
        text(
            "INSERT INTO learning_assist_contents"
            " (course_id,status,source_version,failure_reason,version)"
            " VALUES (:id,'FAILED',0,' provider unavailable ',0)"
        ),
        {"id": seeded["courseId"]},
    )
    db.commit()
    submitted = lecturer.client.post(
        submit_url(seeded["courseId"]),
        json={"version": seeded["version"]},
        headers=lecturer.headers({"Idempotency-Key": str(uuid4())}),
    )
    assert submitted.status_code == 200, submitted.text
    approved = admin.client.post(
        decision_url(seeded["courseId"]),
        json={"action": "APPROVE", "version": seeded["version"]},
        headers=admin.headers({"Idempotency-Key": str(uuid4())}),
    )
    assert approved.status_code == 200, approved.text


def test_approval_revalidates_current_readiness(
    db: Session, actors: ActorFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    lecturer = actors.login(LECTURER_A)
    admin = actors.login(ADMIN)
    seeded = seed_audit_course(db)
    submitted = lecturer.client.post(
        submit_url(seeded["courseId"]),
        json={"version": seeded["version"]},
        headers=lecturer.headers({"Idempotency-Key": str(uuid4())}),
    )
    assert submitted.status_code == 200
    monkeypatch.setattr(
        "app.services.course_audit.validate_course_readiness",
        lambda _snapshot: CourseReadinessResult(ready=False, issues=[]),
    )
    response = admin.client.post(
        decision_url(seeded["courseId"]),
        json={"action": "APPROVE", "version": seeded["version"]},
        headers=admin.headers({"Idempotency-Key": str(uuid4())}),
    )
    assert_error(response, 422, "COURSE_NOT_READY")
    db.rollback()
    assert db.execute(text("SELECT status FROM courses")).scalar_one() == "PENDING_REVIEW"
    assert table_count(db, "course_audit_records") == 1


def test_reject_requires_reason_then_resubmit_and_approve(
    db: Session, actors: ActorFactory
) -> None:
    lecturer = actors.login(LECTURER_A)
    admin = actors.login(ADMIN)
    seeded = seed_audit_course(db)
    course_id = seeded["courseId"]
    version = seeded["version"]
    assert (
        lecturer.client.post(
            submit_url(course_id),
            json={"version": version},
            headers=lecturer.headers({"Idempotency-Key": str(uuid4())}),
        ).status_code
        == 200
    )
    assert_error(
        admin.client.post(
            decision_url(course_id),
            json={"action": "REJECT", "reason": "  ", "version": version},
            headers=admin.headers({"Idempotency-Key": str(uuid4())}),
        ),
        400,
        "VALIDATION_ERROR",
    )
    rejected = admin.client.post(
        decision_url(course_id),
        json={"action": "REJECT", "reason": "补充课程简介", "version": version},
        headers=admin.headers({"Idempotency-Key": str(uuid4())}),
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["data"]["status"] == "REJECTED"
    resubmitted = lecturer.client.post(
        submit_url(course_id),
        json={"version": version},
        headers=lecturer.headers({"Idempotency-Key": str(uuid4())}),
    )
    assert resubmitted.status_code == 200, resubmitted.text
    assert resubmitted.json()["data"]["rejectionReason"] is None
    approved = admin.client.post(
        decision_url(course_id),
        json={"action": "APPROVE", "version": version},
        headers=admin.headers({"Idempotency-Key": str(uuid4())}),
    )
    assert approved.json()["data"]["status"] == "PUBLISHED"
    assert table_count(db, "course_audit_records") == 4


def test_version_state_permission_and_extra_field_errors(db: Session, actors: ActorFactory) -> None:
    lecturer = actors.login(LECTURER_A)
    other = actors.login(LECTURER_B)
    employee = actors.login(EMPLOYEE)
    seeded = seed_audit_course(db)
    url = submit_url(seeded["courseId"])
    assert_error(
        lecturer.client.post(
            url,
            json={"version": seeded["version"] + 1},
            headers=lecturer.headers({"Idempotency-Key": str(uuid4())}),
        ),
        409,
        "VERSION_CONFLICT",
    )
    assert_error(
        other.client.post(
            url,
            json={"version": seeded["version"]},
            headers=other.headers({"Idempotency-Key": str(uuid4())}),
        ),
        404,
        "COURSE_NOT_FOUND",
    )
    assert_error(
        employee.client.post(
            url,
            json={"version": seeded["version"]},
            headers=employee.headers({"Idempotency-Key": str(uuid4())}),
        ),
        403,
        "FORBIDDEN",
    )
    assert_error(
        lecturer.client.post(
            url,
            json={"version": seeded["version"], "completed": True},
            headers=lecturer.headers({"Idempotency-Key": str(uuid4())}),
        ),
        400,
        "VALIDATION_ERROR",
    )
    assert table_count(db, "course_audit_records") == 0


def test_offline_then_republish_without_modification(db: Session, actors: ActorFactory) -> None:
    admin = actors.login(ADMIN)
    seeded = seed_audit_course(db, status="PUBLISHED")
    course_id = seeded["courseId"]
    version = seeded["version"]
    offline = admin.client.patch(
        status_url(course_id),
        json={"action": "OFFLINE", "reason": "内容更新", "version": version},
        headers=admin.headers({"Idempotency-Key": str(uuid4())}),
    )
    assert offline.status_code == 200, offline.text
    republished = admin.client.patch(
        status_url(course_id),
        json={"action": "REPUBLISH", "version": version},
        headers=admin.headers({"Idempotency-Key": str(uuid4())}),
    )
    assert republished.status_code == 200, republished.text
    assert republished.json()["data"]["status"] == "PUBLISHED"
    assert table_count(db, "course_audit_records") == 2


def test_modified_offline_course_requires_new_review(db: Session, actors: ActorFactory) -> None:
    admin = actors.login(ADMIN)
    seeded = seed_audit_course(db, status="PUBLISHED")
    course_id = seeded["courseId"]
    version = seeded["version"]
    assert (
        admin.client.patch(
            status_url(course_id),
            json={"action": "OFFLINE", "version": version},
            headers=admin.headers({"Idempotency-Key": str(uuid4())}),
        ).status_code
        == 200
    )
    updated = admin.client.patch(
        f"/api/v1/management/courses/{course_id}",
        json={"title": "修订后的课程", "version": version},
        headers=admin.headers(),
    )
    assert updated.status_code == 200, updated.text
    next_version = updated.json()["data"]["version"]
    assert_error(
        admin.client.patch(
            status_url(course_id),
            json={"action": "REPUBLISH", "version": next_version},
            headers=admin.headers({"Idempotency-Key": str(uuid4())}),
        ),
        409,
        "INVALID_STATE_TRANSITION",
    )
    submitted = admin.client.post(
        submit_url(course_id),
        json={"version": next_version},
        headers=admin.headers({"Idempotency-Key": str(uuid4())}),
    )
    assert submitted.status_code == 200, submitted.text
    approved = admin.client.post(
        decision_url(course_id),
        json={"action": "APPROVE", "version": next_version},
        headers=admin.headers({"Idempotency-Key": str(uuid4())}),
    )
    assert approved.json()["data"]["status"] == "PUBLISHED"


def test_offline_hides_learner_resources_and_preserves_history(
    db: Session, actors: ActorFactory
) -> None:
    admin = actors.login(ADMIN)
    employee = actors.login(EMPLOYEE)
    seeded = seed_audit_course(db, status="PUBLISHED")
    course_id = seeded["courseId"]
    seed_course_learning_record(db, user_id=employee.user_id, course_id=course_id)
    seed_video_progress(
        db, user_id=employee.user_id, course_id=course_id, video_id=seeded["videoId"]
    )
    db.execute(
        text(
            "UPDATE courses SET cover_status='READY', source_video_id=:video_id,"
            " cover_object_key=:object_key WHERE id=:course_id"
        ),
        {
            "video_id": seeded["videoId"],
            "object_key": f"covers/{course_id}.jpg",
            "course_id": course_id,
        },
    )
    db.commit()
    detail = employee.client.get(f"/api/v1/courses/{course_id}")
    assert detail.status_code == 200
    cover_url = detail.json()["data"]["course"]["cover"]["url"]
    assert (
        admin.client.patch(
            status_url(course_id),
            json={"action": "OFFLINE", "version": seeded["version"]},
            headers=admin.headers({"Idempotency-Key": str(uuid4())}),
        ).status_code
        == 200
    )
    assert_error(employee.client.get(f"/api/v1/courses/{course_id}"), 404, "COURSE_NOT_FOUND")
    assert_error(
        employee.client.get(f"/api/v1/courses/{course_id}/videos/{seeded['videoId']}/stream"),
        404,
        "COURSE_NOT_FOUND",
    )
    assert_error(employee.client.get(cover_url), 404, "COVER_NOT_FOUND")
    assert table_count(db, "video_progress") == 1
    assert table_count(db, "course_learning_records") == 1


def test_audit_list_defaults_to_pending_and_supports_filters(
    db: Session, actors: ActorFactory
) -> None:
    admin = actors.login(ADMIN)
    employee = actors.login(EMPLOYEE)
    pending = seed_audit_course(db, status="PENDING_REVIEW")
    seed_audit_course(db, status="PUBLISHED")
    seed_audit_course(db, status="DRAFT")
    response = admin.client.get("/api/v1/admin/course-audits")
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["total"] == 1
    assert data["items"][0]["courseId"] == pending["courseId"]
    filtered = admin.client.get(
        "/api/v1/admin/course-audits",
        params={"status": "PUBLISHED", "keyword": "不存在", "page": 1, "pageSize": 1},
    )
    assert filtered.status_code == 200
    assert filtered.json()["data"]["total"] == 0
    assert_error(
        admin.client.get("/api/v1/admin/course-audits?status=DRAFT"), 400, "VALIDATION_ERROR"
    )
    assert_error(employee.client.get("/api/v1/admin/course-audits"), 403, "FORBIDDEN")


def test_audit_detail_reuses_full_course_preview(db: Session, actors: ActorFactory) -> None:
    admin = actors.login(ADMIN)
    seeded = seed_audit_course(db, status="PENDING_REVIEW")
    response = admin.client.get(f"/api/v1/admin/courses/{seeded['courseId']}/audit")
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["id"] == seeded["courseId"]
    assert data["sensitivity"] == "NORMAL"
    assert data["version"] == seeded["version"]
    assert data["chapters"] and data["videos"]
    assert data["learningAssist"]["status"] in {"PENDING", "PROCESSING", "READY", "EMPTY", "FAILED"}
    assert data["auditRecords"] == []


def test_audit_records_are_append_only(db: Session, actors: ActorFactory) -> None:
    lecturer = actors.login(LECTURER_A)
    seeded = seed_audit_course(db)
    assert (
        lecturer.client.post(
            submit_url(seeded["courseId"]),
            json={"version": seeded["version"]},
            headers=lecturer.headers({"Idempotency-Key": str(uuid4())}),
        ).status_code
        == 200
    )
    with pytest.raises(DBAPIError):
        db.execute(text("UPDATE course_audit_records SET reason='tampered'"))
    db.rollback()
    with pytest.raises(DBAPIError):
        db.execute(text("DELETE FROM course_audit_records"))
    db.rollback()
    assert table_count(db, "course_audit_records") == 1
