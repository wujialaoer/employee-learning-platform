"""P0-06A 章节/视频管理契约测试，运行在一次性 MariaDB 13.0.2 隔离库。"""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.services import curriculum as curriculum_service
from app.services.video_quota import used_bytes
from tests.test_courses_support import (
    ADMIN,
    EMPLOYEE,
    LECTURER_A,
    LECTURER_B,
    Actor,
    ActorFactory,
    actor_factory,
    anonymous_client,
    assert_error,
    assert_ok,
    build_application,
    course_version,
    create_course,
    isolated_database,
    isolated_engine,
    reload,
    seed_category,
    seed_course,
    seed_curriculum,
    seed_learning_assist,
    seed_learning_session,
    seed_media_job,
    table_count,
    user_id_of,
)


def chapter_path(course_id: str, chapter_id: str) -> str:
    return f"/api/v1/management/courses/{course_id}/chapters/{chapter_id}"


def video_path(course_id: str, video_id: str) -> str:
    return f"/api/v1/management/courses/{course_id}/videos/{video_id}"


def create_chapter(
    actor: Actor,
    course_id: str,
    payload: dict[str, Any],
    *,
    csrf: bool = True,
):
    headers = actor.headers() if csrf else {}
    return actor.client.post(
        f"/api/v1/management/courses/{course_id}/chapters",
        json=payload,
        headers=headers,
    )


def patch_chapter(actor: Actor, course_id: str, chapter_id: str, payload: dict[str, Any]):
    return actor.client.patch(
        chapter_path(course_id, chapter_id), json=payload, headers=actor.headers()
    )


def patch_video(actor: Actor, course_id: str, video_id: str, payload: dict[str, Any]):
    return actor.client.patch(
        video_path(course_id, video_id), json=payload, headers=actor.headers()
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


@pytest.fixture
def client(application: FastAPI) -> Iterator[TestClient]:
    with anonymous_client(application) as test_client:
        yield test_client


def seed_editable_course(db: Session, username: str = LECTURER_A) -> dict[str, Any]:
    category_id = seed_category(db)
    lecturer_id = user_id_of(db, username)
    return seed_course(
        db,
        lecturer_id=lecturer_id,
        category_id=category_id,
        with_curriculum=True,
    )


def test_create_chapter_increments_parent_version_and_rejects_duplicate_sort(
    actors: Any, db: Session
) -> None:
    lecturer = actors.login(LECTURER_A)
    seeded = seed_editable_course(db)
    before = course_version(db, seeded["courseId"])

    response = create_chapter(
        lecturer,
        seeded["courseId"],
        {"title": "第二章", "sortOrder": 2, "enabled": True},
    )
    data = assert_ok(response, status_code=201)
    assert data["chapter"]["title"] == "第二章"
    assert data["chapter"]["version"] == 0
    assert data["courseVersion"] == before + 1
    reload(db)
    assists = db.execute(
        text(
            "SELECT content_version, status FROM media_jobs"
            " WHERE course_id = :course_id AND type = 'LEARNING_ASSIST'"
        ),
        {"course_id": seeded["courseId"]},
    ).all()
    assert assists == [(data["courseVersion"], "PENDING")]

    duplicate = create_chapter(
        lecturer,
        seeded["courseId"],
        {"title": "重复排序", "sortOrder": 2},
    )
    assert_error(duplicate, 400, "VALIDATION_ERROR")
    assert (
        table_count(
            db,
            "course_chapters",
            where="course_id = :course_id",
            params={"course_id": seeded["courseId"]},
        )
        == 2
    )


def test_chapter_update_uses_resource_version_and_returns_latest_course_version(
    actors: Any, db: Session
) -> None:
    lecturer = actors.login(LECTURER_A)
    seeded = seed_editable_course(db)
    course_id = seeded["courseId"]
    chapter_id = seeded["chapterId"]
    before = course_version(db, course_id)

    stale = patch_chapter(
        lecturer,
        course_id,
        chapter_id,
        {"title": "过期标题", "version": 1},
    )
    payload = assert_error(stale, 409, "VERSION_CONFLICT")
    assert payload["data"] == {"version": 0, "courseVersion": before}

    updated = assert_ok(
        patch_chapter(
            lecturer,
            course_id,
            chapter_id,
            {"title": "最新标题", "sortOrder": 3, "version": 0},
        )
    )
    assert updated["chapter"]["version"] == 1
    assert updated["courseVersion"] == before + 1
    assert course_version(db, course_id) == before + 1


def test_chapter_title_update_reschedules_learning_assist(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    seeded = seed_editable_course(db)
    course_id = seeded["courseId"]
    before = course_version(db, course_id)
    seed_learning_assist(db, course_id=course_id, status="READY", source_version=before)
    old_job_id = seed_media_job(
        db,
        course_id=course_id,
        job_type="LEARNING_ASSIST",
        status="PENDING",
        content_version=before,
    )

    data = assert_ok(
        patch_chapter(
            lecturer,
            course_id,
            seeded["chapterId"],
            {"title": "仅修改章节标题", "version": 0},
        )
    )
    reload(db)
    rows = db.execute(
        text(
            "SELECT id, status, content_version FROM media_jobs"
            " WHERE course_id = :course_id AND type = 'LEARNING_ASSIST' ORDER BY created_at"
        ),
        {"course_id": course_id},
    ).all()
    assert rows[0][0] == old_job_id
    assert rows[0][1] == "CANCELLED"
    assert rows[1][1] == "PENDING"
    assert rows[1][2] == data["courseVersion"]
    content = db.execute(
        text(
            "SELECT status, source_version, summary FROM learning_assist_contents"
            " WHERE course_id = :course_id"
        ),
        {"course_id": course_id},
    ).one()
    assert content[0] == "PENDING"
    assert content[1] == data["courseVersion"]
    assert content[2] is None


def test_video_metadata_is_read_only_and_video_update_uses_version(
    actors: Any, db: Session
) -> None:
    lecturer = actors.login(LECTURER_A)
    seeded = seed_editable_course(db)
    course_id = seeded["courseId"]
    video_id = seeded["videoId"]

    invalid = patch_video(
        lecturer,
        course_id,
        video_id,
        {"title": "尝试修改元数据", "durationSec": 1, "version": 0},
    )
    assert_error(invalid, 400, "VALIDATION_ERROR")

    current = assert_ok(lecturer.client.get(video_path(course_id, video_id)))
    assert current["durationSec"] == 600
    assert current["width"] == 1920
    assert current["height"] == 1080

    stale = patch_video(lecturer, course_id, video_id, {"title": "过期", "version": 1})
    assert_error(stale, 409, "VERSION_CONFLICT")
    before = course_version(db, course_id)
    seed_learning_assist(db, course_id=course_id, status="READY", source_version=before)
    old_job_id = seed_media_job(
        db,
        course_id=course_id,
        job_type="LEARNING_ASSIST",
        status="PENDING",
        content_version=before,
    )
    updated = assert_ok(
        patch_video(lecturer, course_id, video_id, {"title": "视频新标题", "version": 0})
    )
    assert updated["video"]["version"] == 1
    assert updated["video"]["durationSec"] == 600
    assert updated["courseVersion"] >= 2
    rows = db.execute(
        text(
            "SELECT id, status, content_version FROM media_jobs"
            " WHERE course_id = :course_id AND type = 'LEARNING_ASSIST' ORDER BY created_at"
        ),
        {"course_id": course_id},
    ).all()
    assert rows[0][0] == old_job_id
    assert rows[0][1] == "CANCELLED"
    assert rows[1][1] == "PENDING"
    assert rows[1][2] == updated["courseVersion"]
    content = db.execute(
        text(
            "SELECT status, source_version, summary FROM learning_assist_contents"
            " WHERE course_id = :course_id"
        ),
        {"course_id": course_id},
    ).one()
    assert content[0] == "PENDING"
    assert content[1] == updated["courseVersion"]
    assert content[2] is None


def test_learning_history_freezes_structure_even_for_admin_offline_course(
    actors: Any, db: Session
) -> None:
    admin = actors.login(ADMIN)
    category_id = seed_category(db)
    lecturer_id = user_id_of(db, LECTURER_A)
    employee_id = user_id_of(db, EMPLOYEE)
    seeded = seed_course(
        db,
        lecturer_id=lecturer_id,
        category_id=category_id,
        status="PUBLISHED",
    )
    seed_learning_session(
        db,
        user_id=employee_id,
        course_id=seeded["courseId"],
        video_id=seeded["videoId"],
    )
    db.execute(
        text("UPDATE courses SET status = 'OFFLINE' WHERE id = :course_id"),
        {"course_id": seeded["courseId"]},
    )
    db.commit()

    response = create_chapter(
        admin,
        seeded["courseId"],
        {"title": "学习后新增", "sortOrder": 9},
    )
    assert_error(response, 409, "COURSE_HAS_LEARNING_HISTORY")
    assert (
        table_count(
            db,
            "course_chapters",
            where="course_id = :course_id",
            params={"course_id": seeded["courseId"]},
        )
        == 1
    )


def test_published_course_rejects_structure_edit_with_content_locked(
    actors: Any, db: Session
) -> None:
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)
    seeded = seed_course(
        db,
        lecturer_id=lecturer.user_id,
        category_id=category_id,
        status="PUBLISHED",
    )
    response = create_chapter(
        lecturer,
        seeded["courseId"],
        {"title": "锁定章节", "sortOrder": 8},
    )
    assert_error(response, 409, "COURSE_CONTENT_LOCKED")


def test_delete_video_cleans_jobs_logs_quota_and_schedules_refresh(
    actors: Any, db: Session
) -> None:
    lecturer = actors.login(LECTURER_A)
    seeded = seed_editable_course(db)
    course_id = seeded["courseId"]
    video_id = seeded["videoId"]
    seed_media_job(db, course_id=course_id, job_type="VIDEO_METADATA", video_id=video_id)
    db.execute(
        text(
            "UPDATE courses SET source_video_id = :video_id, cover_status = 'READY',"
            " cover_object_key = 'covers/test.jpg' WHERE id = :course_id"
        ),
        {"video_id": video_id, "course_id": course_id},
    )
    db.commit()
    before_version = course_version(db, course_id)
    before_used = used_bytes(db, lecturer.user_id)

    response = lecturer.client.delete(video_path(course_id, video_id), headers=lecturer.headers())
    data = assert_ok(response)
    assert data["courseVersion"] == before_version + 1
    assert table_count(db, "videos", where="id = :video_id", params={"video_id": video_id}) == 0
    assert (
        table_count(db, "media_jobs", where="video_id = :video_id", params={"video_id": video_id})
        == 0
    )
    # 删除数据库行只登记异步清理；raw 对象确认删除前仍占用讲师配额。
    assert used_bytes(db, lecturer.user_id) == before_used

    row = db.execute(
        text(
            "SELECT detail_json FROM operation_logs"
            " WHERE action = 'VIDEO_DELETE_CLEANUP' AND target_id = :video_id"
        ),
        {"video_id": video_id},
    ).scalar_one()
    detail = json.loads(str(row))
    assert detail["rawObjectKey"].startswith("raw/")
    assert any(key.startswith("derived/") for key in detail["derivedObjectKeys"])
    assert detail["retryable"] is True
    assert detail["storageDeleted"] is False

    course = db.execute(
        text(
            "SELECT source_video_id, cover_status, cover_object_key FROM courses"
            " WHERE id = :course_id"
        ),
        {"course_id": course_id},
    ).one()
    assert course[0] is None
    assert course[1] == "PLACEHOLDER"
    assert course[2] is None


def test_delete_chapter_cleans_all_videos_and_writes_retryable_logs(
    actors: Any, db: Session
) -> None:
    lecturer = actors.login(LECTURER_A)
    seeded = seed_editable_course(db)
    course_id = seeded["courseId"]
    chapter_id = seeded["chapterId"]
    seed_media_job(db, course_id=course_id, job_type="VIDEO_METADATA", video_id=seeded["videoId"])

    response = lecturer.client.delete(
        chapter_path(course_id, chapter_id), headers=lecturer.headers()
    )
    assert_ok(response)
    assert (
        table_count(
            db, "videos", where="chapter_id = :chapter_id", params={"chapter_id": chapter_id}
        )
        == 0
    )
    assert (
        table_count(
            db, "media_jobs", where="video_id = :video_id", params={"video_id": seeded["videoId"]}
        )
        == 0
    )
    assert (
        table_count(
            db, "course_chapters", where="id = :chapter_id", params={"chapter_id": chapter_id}
        )
        == 0
    )
    assert table_count(db, "operation_logs", where="action = 'VIDEO_DELETE_CLEANUP'") == 1
    assert table_count(db, "operation_logs", where="action = 'CHAPTER_DELETE_CLEANUP'") == 1


def test_delete_video_schedules_cover_and_learning_assist_for_next_valid_video(
    actors: Any, db: Session
) -> None:
    lecturer = actors.login(LECTURER_A)
    seeded = seed_editable_course(db)
    second = seed_curriculum(
        db,
        course_id=seeded["courseId"],
        chapter_title="第二章",
        chapter_sort_order=2,
    )

    response = lecturer.client.delete(
        video_path(seeded["courseId"], seeded["videoId"]),
        headers=lecturer.headers(),
    )
    data = assert_ok(response)
    rows = db.execute(
        text(
            "SELECT type, video_id, content_version, status FROM media_jobs"
            " WHERE course_id = :course_id AND status = 'PENDING' ORDER BY type"
        ),
        {"course_id": seeded["courseId"]},
    ).all()
    assert [(row[0], row[1], row[2], row[3]) for row in rows] == [
        ("COVER_EXTRACT", second["videoId"], data["courseVersion"], "PENDING"),
        ("LEARNING_ASSIST", None, data["courseVersion"], "PENDING"),
    ]


def test_update_video_retries_record_changed(
    actors: Any, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    lecturer = actors.login(LECTURER_A)
    seeded = seed_editable_course(db)
    original = curriculum_service.schedule_refresh_jobs
    calls = 0

    def flaky_schedule(db: Session, course_id: str) -> None:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise OperationalError("update", {}, Exception(1020, "record changed"))
        original(db, course_id)

    monkeypatch.setattr(curriculum_service, "schedule_refresh_jobs", flaky_schedule)
    response = patch_video(
        lecturer,
        seeded["courseId"],
        seeded["videoId"],
        {"title": "重试后更新", "version": 0},
    )
    assert_ok(response)
    assert calls == 2


def test_delete_last_video_clears_cover_and_learning_assist(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    seeded = seed_editable_course(db)
    course_id = seeded["courseId"]
    before = course_version(db, course_id)
    seed_learning_assist(db, course_id=course_id, status="READY", source_version=before)
    db.execute(
        text(
            "UPDATE courses SET source_video_id = :video_id, cover_status = 'READY',"
            " cover_object_key = 'covers/test.jpg' WHERE id = :course_id"
        ),
        {"video_id": seeded["videoId"], "course_id": course_id},
    )
    db.commit()
    old_job_id = seed_media_job(
        db,
        course_id=course_id,
        job_type="LEARNING_ASSIST",
        status="PENDING",
        content_version=before,
    )

    response = lecturer.client.delete(
        video_path(course_id, seeded["videoId"]),
        headers=lecturer.headers(),
    )
    data = assert_ok(response)
    reload(db)
    course = db.execute(
        text(
            "SELECT source_video_id, cover_status, cover_object_key FROM courses"
            " WHERE id = :course_id"
        ),
        {"course_id": course_id},
    ).one()
    assert course[0] is None
    assert course[1] == "PLACEHOLDER"
    assert course[2] is None
    job = db.execute(
        text("SELECT status FROM media_jobs WHERE id = :job_id"),
        {"job_id": old_job_id},
    ).scalar_one()
    assert job == "CANCELLED"
    content = db.execute(
        text(
            "SELECT status, source_version, summary FROM learning_assist_contents"
            " WHERE course_id = :course_id"
        ),
        {"course_id": course_id},
    ).one()
    assert content[0] == "PENDING"
    assert content[1] == data["courseVersion"]
    assert content[2] is None
    assert table_count(
        db,
        "media_jobs",
        where="course_id = :course_id AND status IN ('PENDING','RUNNING','RETRY_WAIT')",
        params={"course_id": course_id},
    ) == 0


def test_delete_video_retries_transient_deadlock(
    actors: Any, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    lecturer = actors.login(LECTURER_A)
    seeded = seed_editable_course(db)
    original = curriculum_service.cleanup_video
    calls = 0

    def flaky_cleanup(*args: Any, **kwargs: Any) -> None:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise OperationalError("delete", {}, Exception(1213, "deadlock"))
        original(*args, **kwargs)

    monkeypatch.setattr(curriculum_service, "cleanup_video", flaky_cleanup)
    response = lecturer.client.delete(
        video_path(seeded["courseId"], seeded["videoId"]),
        headers=lecturer.headers(),
    )
    assert_ok(response)
    assert calls == 2


def test_disabling_cover_source_video_clears_cover_and_schedules_next_source(
    actors: Any, db: Session
) -> None:
    lecturer = actors.login(LECTURER_A)
    seeded = seed_editable_course(db)
    course_id = seeded["courseId"]
    second = seed_curriculum(
        db,
        course_id=course_id,
        chapter_title="第二章",
        chapter_sort_order=2,
    )
    db.execute(
        text(
            "UPDATE courses SET source_video_id = :video_id, cover_status = 'READY',"
            " cover_object_key = 'covers/test.jpg' WHERE id = :course_id"
        ),
        {"video_id": seeded["videoId"], "course_id": course_id},
    )
    db.commit()

    data = assert_ok(
        patch_video(
            lecturer,
            course_id,
            seeded["videoId"],
            {"enabled": False, "version": 0},
        )
    )
    course = db.execute(
        text(
            "SELECT source_video_id, cover_status, cover_object_key FROM courses"
            " WHERE id = :course_id"
        ),
        {"course_id": course_id},
    ).one()
    assert course[0] is None
    assert course[1] == "PLACEHOLDER"
    assert course[2] is None
    rows = db.execute(
        text(
            "SELECT type, video_id, content_version, status FROM media_jobs"
            " WHERE course_id = :course_id AND status = 'PENDING' ORDER BY type"
        ),
        {"course_id": course_id},
    ).all()
    assert [(row[0], row[1], row[2], row[3]) for row in rows] == [
        ("COVER_EXTRACT", second["videoId"], data["courseVersion"], "PENDING"),
        ("LEARNING_ASSIST", None, data["courseVersion"], "PENDING"),
    ]


def test_other_lecturer_cannot_manage_or_read_hidden_video(actors: Any, db: Session) -> None:
    owner = actors.login(LECTURER_A)
    other = actors.login(LECTURER_B)
    seeded = seed_editable_course(db, LECTURER_A)

    hidden = other.client.get(video_path(seeded["courseId"], seeded["videoId"]))
    assert_error(hidden, 404, "COURSE_NOT_FOUND")
    denied = other.client.patch(
        video_path(seeded["courseId"], seeded["videoId"]),
        json={"title": "越权", "version": 0},
        headers=other.headers(),
    )
    assert_error(denied, 404, "COURSE_NOT_FOUND")
    assert owner.client.get(video_path(seeded["courseId"], seeded["videoId"])).status_code == 200


def test_chapter_write_requires_csrf(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    seeded = seed_editable_course(db)
    response = create_chapter(
        lecturer,
        seeded["courseId"],
        {"title": "无 CSRF", "sortOrder": 5},
        csrf=False,
    )
    assert_error(response, 403, "CSRF_TOKEN_MISSING")
    assert (
        table_count(
            db,
            "course_chapters",
            where="course_id = :course_id",
            params={"course_id": seeded["courseId"]},
        )
        == 1
    )


def test_creating_course_then_chapter_keeps_latest_parent_version(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)
    created = assert_ok(
        create_course(
            lecturer,
            category_id=category_id,
            title="章节时序课程",
            summary="课程简介",
            idempotency_key="chapter-version-flow",
        ),
        status_code=201,
    )
    chapter = assert_ok(
        create_chapter(
            lecturer,
            created["id"],
            {"title": "第一章", "sortOrder": 1},
        ),
        status_code=201,
    )
    assert chapter["courseVersion"] == 1
    detail = assert_ok(lecturer.client.get(f"/api/v1/management/courses/{created['id']}"))
    assert detail["version"] == 1
    assert detail["chapters"][0]["id"] == chapter["chapter"]["id"]


def test_database_cleanup_does_not_disable_foreign_keys(db: Session) -> None:
    row = db.execute(text("SELECT @@FOREIGN_KEY_CHECKS")).scalar_one()
    assert int(row) == 1
    reload(db)
