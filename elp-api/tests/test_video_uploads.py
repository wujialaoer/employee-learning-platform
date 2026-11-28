"""P0-06B 视频上传初始化、幂等、配额与确认测试。"""

from __future__ import annotations

import base64
import json
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.services import uploads as upload_service
from app.services.video_quota import used_bytes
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
    reload,
    seed_category,
    seed_course,
    table_count,
    user_id_of,
)

UPLOAD_PATH = "/api/v1/management/courses/{courseId}/videos/uploads"
COMPLETE_PATH = "/api/v1/management/courses/{courseId}/videos/{videoId}/upload-complete"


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


def seed_editable(db: Session, username: str = LECTURER_A) -> dict[str, Any]:
    return seed_course(
        db,
        lecturer_id=user_id_of(db, username),
        category_id=seed_category(db),
        with_curriculum=True,
    )


def payload(**overrides: Any) -> dict[str, Any]:
    seeded = overrides.pop("chapterId")
    return {
        "chapterId": seeded,
        "title": "上传视频",
        "fileName": "lesson.mp4",
        "sizeBytes": 1024,
        "contentType": "video/mp4",
        **overrides,
    }


def start_upload(
    actor: ActorFactory,
    course_id: str,
    body: dict[str, Any],
    key: str | None = "upload-key",
    *,
    csrf: bool = True,
):
    headers = actor.headers() if csrf else {}
    if key is not None:
        headers["Idempotency-Key"] = key
    return actor.client.post(
        UPLOAD_PATH.format(courseId=course_id),
        json=body,
        headers=headers,
    )


def test_missing_idempotency_key_returns_400_without_write(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    seeded = seed_editable(db)
    response = start_upload(
        lecturer,
        seeded["courseId"],
        payload(chapterId=seeded["chapterId"]),
        key=None,
    )
    assert_error(response, 400, "INVALID_REQUEST")
    assert table_count(db, "videos") == 1
    assert table_count(db, "idempotency_keys") == 0


def test_initialize_returns_public_post_policy_and_reserves_quota(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    seeded = seed_editable(db)
    before = used_bytes(db, lecturer.user_id)

    data = assert_ok(
        start_upload(
            lecturer,
            seeded["courseId"],
            payload(chapterId=seeded["chapterId"]),
        ),
        status_code=201,
    )
    assert data["uploadMethod"] == "POST"
    assert data["fileField"] == "file"
    assert data["uploadUrl"].startswith("http://localhost:9000")
    assert "minio:9000" not in data["uploadUrl"]
    assert data["usedBytes"] == before + 1024
    assert data["quotaBytes"] >= data["usedBytes"]
    assert data["uploadId"] == data["videoId"]
    assert data["formFields"]["key"].startswith(f"raw/{lecturer.user_id}/{data['videoId']}/")
    assert data["formFields"]["Content-Type"] == "video/mp4"
    assert "x-amz-signature" in data["formFields"]
    assert "x-amz-credential" in data["formFields"]
    assert "x-amz-date" in data["formFields"]

    policy = json.loads(base64.b64decode(data["formFields"]["policy"]).decode("utf-8"))
    conditions = policy["conditions"]
    assert ["content-length-range", 1, data["maxSizeBytes"]] in conditions
    assert any(
        isinstance(condition, dict) and condition.get("Content-Type") == "video/mp4"
        for condition in conditions
    )
    reload(db)
    row = db.execute(
        text("SELECT status, object_key, size_bytes FROM videos WHERE id = :video_id"),
        {"video_id": data["videoId"]},
    ).one()
    assert row[0] == "UPLOADING"
    assert row[1] == data["formFields"]["key"]
    assert row[2] == 1024
    assert table_count(db, "idempotency_keys") == 1


def test_same_key_and_body_replays_without_duplicate_reservation(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    seeded = seed_editable(db)
    body = payload(chapterId=seeded["chapterId"])
    first = assert_ok(start_upload(lecturer, seeded["courseId"], body), status_code=201)
    replay = assert_ok(start_upload(lecturer, seeded["courseId"], body), status_code=201)
    assert replay == first
    assert table_count(db, "videos") == 2
    assert table_count(db, "idempotency_keys") == 1


def test_same_key_with_different_body_returns_conflict(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    seeded = seed_editable(db)
    first = assert_ok(
        start_upload(lecturer, seeded["courseId"], payload(chapterId=seeded["chapterId"])),
        status_code=201,
    )
    conflict = start_upload(
        lecturer,
        seeded["courseId"],
        payload(chapterId=seeded["chapterId"], title="不同标题"),
    )
    assert_error(conflict, 409, "IDEMPOTENCY_CONFLICT")
    assert table_count(db, "videos") == 2
    assert first["videoId"] != ""


def test_size_type_and_path_validation_do_not_create_video(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    seeded = seed_editable(db)
    base = payload(chapterId=seeded["chapterId"])

    assert_error(
        start_upload(
            lecturer, seeded["courseId"], {**base, "contentType": "video/webm"}, key="type"
        ),
        415,
        "UNSUPPORTED_MEDIA_TYPE",
    )
    assert_error(
        start_upload(
            lecturer, seeded["courseId"], {**base, "sizeBytes": 2_147_483_649}, key="large"
        ),
        413,
        "UPLOAD_TOO_LARGE",
    )
    assert_error(
        start_upload(
            lecturer, seeded["courseId"], {**base, "fileName": "../lesson.mp4"}, key="path"
        ),
        400,
        "VALIDATION_ERROR",
    )
    assert table_count(db, "videos") == 1


def test_quota_exceeded_does_not_create_video(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    seeded = seed_editable(db)
    db.execute(
        text("UPDATE videos SET size_bytes = 9437184000 WHERE id = :video_id"),
        {"video_id": seeded["videoId"]},
    )
    db.commit()

    response = start_upload(
        lecturer,
        seeded["courseId"],
        payload(chapterId=seeded["chapterId"], sizeBytes=2_147_483_648),
        key="quota",
    )
    assert_error(response, 413, "STORAGE_QUOTA_EXCEEDED")
    assert table_count(db, "videos") == 1
    assert table_count(db, "idempotency_keys") == 0


def test_complete_upload_sets_processing_and_creates_one_metadata_job(
    actors: Any, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    lecturer = actors.login(LECTURER_A)
    seeded = seed_editable(db)
    upload = assert_ok(
        start_upload(
            lecturer,
            seeded["courseId"],
            payload(chapterId=seeded["chapterId"]),
        ),
        status_code=201,
    )
    monkeypatch.setattr(upload_service, "_head_object", lambda *_args: ("video/mp4", 1024))
    monkeypatch.setattr(upload_service, "_validate_mp4_header", lambda *_args: None)
    monkeypatch.setattr(upload_service, "_copy_to_final_key", lambda *_args: None)
    monkeypatch.setattr(upload_service, "_delete_upload_key", lambda *_args: None)

    response = lecturer.client.post(
        COMPLETE_PATH.format(courseId=seeded["courseId"], videoId=upload["videoId"]),
        json={"uploadId": upload["uploadId"]},
        headers=lecturer.headers(),
    )
    data = assert_ok(response, status_code=202)
    assert data["status"] == "PROCESSING"
    assert data["video"]["status"] == "PROCESSING"
    assert data["quotaBytes"] >= data["usedBytes"]
    assert table_count(db, "media_jobs", where="type = 'VIDEO_METADATA'") == 1

    repeated = lecturer.client.post(
        COMPLETE_PATH.format(courseId=seeded["courseId"], videoId=upload["videoId"]),
        json={"uploadId": upload["uploadId"]},
        headers=lecturer.headers(),
    )
    repeated_data = assert_ok(repeated, status_code=202)
    assert repeated_data["status"] == "PROCESSING"
    assert table_count(db, "media_jobs", where="type = 'VIDEO_METADATA'") == 1


def test_complete_rejects_wrong_upload_id(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    seeded = seed_editable(db)
    upload = assert_ok(
        start_upload(lecturer, seeded["courseId"], payload(chapterId=seeded["chapterId"])),
        status_code=201,
    )
    response = lecturer.client.post(
        COMPLETE_PATH.format(courseId=seeded["courseId"], videoId=upload["videoId"]),
        json={"uploadId": "10000000-0000-4000-8000-000000000099"},
        headers=lecturer.headers(),
    )
    assert_error(response, 404, "NOT_FOUND")


def test_complete_maps_object_type_size_and_corruption_errors(
    actors: Any, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    lecturer = actors.login(LECTURER_A)
    seeded = seed_editable(db)
    upload = assert_ok(
        start_upload(lecturer, seeded["courseId"], payload(chapterId=seeded["chapterId"])),
        status_code=201,
    )
    path = COMPLETE_PATH.format(courseId=seeded["courseId"], videoId=upload["videoId"])

    monkeypatch.setattr(upload_service, "_head_object", lambda *_args: ("video/webm", 1024))
    assert_error(
        lecturer.client.post(
            path, json={"uploadId": upload["uploadId"]}, headers=lecturer.headers()
        ),
        415,
        "UNSUPPORTED_MEDIA_TYPE",
    )

    monkeypatch.setattr(upload_service, "_head_object", lambda *_args: ("video/mp4", 2_147_483_649))
    assert_error(
        lecturer.client.post(
            path, json={"uploadId": upload["uploadId"]}, headers=lecturer.headers()
        ),
        413,
        "UPLOAD_TOO_LARGE",
    )

    monkeypatch.setattr(upload_service, "_head_object", lambda *_args: ("video/mp4", 1024))
    monkeypatch.setattr(
        upload_service,
        "_validate_mp4_header",
        lambda *_args: (_ for _ in ()).throw(
            upload_service.AuthError(422, "VIDEO_METADATA_INVALID", "Invalid MP4")
        ),
    )
    assert_error(
        lecturer.client.post(
            path, json={"uploadId": upload["uploadId"]}, headers=lecturer.headers()
        ),
        422,
        "VIDEO_METADATA_INVALID",
    )


def test_upload_requires_csrf_and_course_ownership(actors: Any, db: Session) -> None:
    owner = actors.login(LECTURER_A)
    other = actors.login(LECTURER_B)
    employee = actors.login(EMPLOYEE)
    seeded = seed_editable(db)
    body = payload(chapterId=seeded["chapterId"])

    assert_error(
        start_upload(owner, seeded["courseId"], body, csrf=False), 403, "CSRF_TOKEN_MISSING"
    )
    assert_error(
        start_upload(other, seeded["courseId"], body, key="other"), 404, "COURSE_NOT_FOUND"
    )
    assert_error(start_upload(employee, seeded["courseId"], body, key="employee"), 403, "FORBIDDEN")
