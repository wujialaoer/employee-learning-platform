"""P0-08C 封面提取、刷新、鉴权、ETag/304 与 404/410 测试。"""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Iterator
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core import security
from app.core.config import Settings
from app.services import course_covers as course_covers_service
from app.services.cover_tokens import issue_cover_token, verify_cover_token
from app.services.media import covers as covers_service
from app.services.media.covers import process_cover_job
from app.services.media_queue import claim_job
from tests.test_courses_support import (
    ADMIN,
    EMPLOYEE,
    LECTURER_A,
    LECTURER_B,
    ActorFactory,
    actor_factory,
    anonymous_client,
    assert_error,
    assert_ok,
    build_application,
    isolated_database,
    isolated_engine,
    seed_category,
    seed_course,
    seed_media_job,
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


@pytest.fixture
def client(application: FastAPI) -> Iterator[Any]:
    with anonymous_client(application) as test_client:
        yield test_client


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        app_env="test",
        worker_temp_dir=str(tmp_path / "worker"),
        minio_bucket="test-bucket",
        minio_access_key="test-access",
        minio_secret_key="test-secret",
    )


@pytest.fixture(scope="session")
def sample_mp4(tmp_path_factory: pytest.TempPathFactory) -> Path:
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg not installed")
    path = tmp_path_factory.mktemp("cover-media") / "sample.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=red:s=320x240:d=1",
            "-an",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(path),
        ],
        check=True,
        capture_output=True,
    )
    return path


def seed_cover_course(
    db: Session, *, status: str = "DRAFT", curriculum: bool = True
) -> dict[str, Any]:
    return seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=seed_category(db, name=f"封面-{status}-{curriculum}"),
        status=status,
        with_curriculum=curriculum,
    )


def test_cover_token_roundtrip_and_tamper_detection() -> None:
    token = issue_cover_token(
        course_id="course-1",
        object_key="covers/course-1/video-1/1.jpg",
        source_video_id="video-1",
        course_version=2,
        secret="secret",
    )
    parsed = verify_cover_token(token, "secret")
    assert parsed is not None
    assert parsed.course_id == "course-1"
    assert parsed.course_version == 2
    assert "course-1" not in token
    assert "covers/" not in token
    assert verify_cover_token(token + "tamper", "secret") is None


def test_placeholder_requires_auth_and_uses_private_cache(client: Any, actors: Any) -> None:
    assert_error(client.get("/api/v1/files/course-covers/placeholder"), 401, "UNAUTHENTICATED")
    employee = actors.login(EMPLOYEE)
    response = employee.client.get("/api/v1/files/course-covers/placeholder")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("image/svg+xml")
    assert response.headers["cache-control"] == "private, max-age=3600"


def test_dynamic_cover_etag_304_and_gone(
    actors: Any,
    db: Session,
    application: FastAPI,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    employee = actors.login(EMPLOYEE)
    visitor = actors.login(LECTURER_B)
    seeded = seed_cover_course(db, status="PUBLISHED")
    db.execute(
        text(
            "UPDATE courses SET cover_status = 'READY', cover_object_key = :key,"
            " source_video_id = :video_id WHERE id = :course_id"
        ),
        {
            "key": "covers/test/cover.jpg",
            "video_id": seeded["videoId"],
            "course_id": seeded["courseId"],
        },
    )
    db.commit()
    version = int(
        db.execute(
            text("SELECT version FROM courses WHERE id = :course_id"),
            {"course_id": seeded["courseId"]},
        ).scalar_one()
    )
    token = issue_cover_token(
        course_id=seeded["courseId"],
        object_key="covers/test/cover.jpg",
        source_video_id=seeded["videoId"],
        course_version=version,
        secret=security.auth_key(application.state.settings.minio_secret_key),
    )

    closed_streams: list[bool] = []

    class TrackingBody(BytesIO):
        def close(self) -> None:
            closed_streams.append(True)
            super().close()

    class FakeS3:
        def head_object(self, *, Bucket: str, Key: str):
            assert (
                Bucket == application.state.settings.minio_bucket and Key == "covers/test/cover.jpg"
            )
            return {"ETag": '"object-revision-1"'}

        def get_object(self, *, Bucket: str, Key: str):
            assert (
                Bucket == application.state.settings.minio_bucket and Key == "covers/test/cover.jpg"
            )
            return {"Body": TrackingBody(b"jpeg-bytes")}

    monkeypatch.setattr(course_covers_service, "_s3", lambda _settings: FakeS3())
    path = f"/api/v1/files/course-covers/{token}"
    response = employee.client.get(path)
    assert response.status_code == 200
    assert response.content == b"jpeg-bytes"
    assert len(closed_streams) == 1
    assert response.headers["cache-control"] == "private, max-age=300, must-revalidate"
    etag = response.headers["etag"]
    assert employee.client.get(path, headers={"If-None-Match": etag}).status_code == 304
    assert visitor.client.get(path).status_code == 200

    db.execute(
        text("UPDATE courses SET cover_object_key = 'covers/test/new.jpg' WHERE id = :course_id"),
        {"course_id": seeded["courseId"]},
    )
    db.commit()
    assert_error(employee.client.get(path), 410, "COVER_GONE")
    assert_error(
        employee.client.get("/api/v1/files/course-covers/cov_invalid"), 404, "COVER_NOT_FOUND"
    )


def test_hidden_course_cover_is_not_readable_by_employee(
    actors: Any, db: Session, application: FastAPI
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_cover_course(db, status="DRAFT")
    db.execute(
        text(
            "UPDATE courses SET cover_status = 'READY', cover_object_key = 'covers/test/draft.jpg',"
            " source_video_id = :video_id WHERE id = :course_id"
        ),
        {"video_id": seeded["videoId"], "course_id": seeded["courseId"]},
    )
    db.commit()
    version = int(
        db.execute(
            text("SELECT version FROM courses WHERE id = :id"), {"id": seeded["courseId"]}
        ).scalar_one()
    )
    token = issue_cover_token(
        course_id=seeded["courseId"],
        object_key="covers/test/draft.jpg",
        source_video_id=seeded["videoId"],
        course_version=version,
        secret=security.auth_key(application.state.settings.minio_secret_key),
    )
    assert_error(
        employee.client.get(f"/api/v1/files/course-covers/{token}"), 404, "COVER_NOT_FOUND"
    )


def test_course_responses_return_signed_ready_cover_urls(actors: Any, db: Session) -> None:
    employee = actors.login(EMPLOYEE)
    owner = actors.login(LECTURER_A)
    seeded = seed_cover_course(db, status="PUBLISHED")
    db.execute(
        text(
            "UPDATE courses SET cover_status = 'READY',"
            " cover_object_key = 'covers/test/signed.jpg',"
            " source_video_id = :video_id WHERE id = :course_id"
        ),
        {"video_id": seeded["videoId"], "course_id": seeded["courseId"]},
    )
    db.commit()

    learner = assert_ok(employee.client.get(f"/api/v1/courses/{seeded['courseId']}"))
    management = assert_ok(owner.client.get(f"/api/v1/management/courses/{seeded['courseId']}"))
    assert learner["course"]["cover"]["url"].startswith("/api/v1/files/course-covers/cov2_")
    assert management["cover"]["url"].startswith("/api/v1/files/course-covers/cov2_")


def test_refresh_is_idempotent_and_requires_valid_video(actors: Any, db: Session) -> None:
    owner = actors.login(LECTURER_A)
    seeded = seed_cover_course(db, curriculum=True)
    path = f"/api/v1/management/courses/{seeded['courseId']}/cover/refresh"

    assert_error(owner.client.post(path, headers=owner.headers()), 400, "INVALID_REQUEST")
    first = assert_ok(
        owner.client.post(path, headers=owner.headers({"Idempotency-Key": "cover-key"})),
        status_code=202,
    )
    replay = assert_ok(
        owner.client.post(path, headers=owner.headers({"Idempotency-Key": "cover-key"})),
        status_code=202,
    )
    assert replay == first
    assert first["status"] == "PENDING"

    empty = seed_cover_course(db, curriculum=False)
    assert_error(
        owner.client.post(
            f"/api/v1/management/courses/{empty['courseId']}/cover/refresh",
            headers=owner.headers({"Idempotency-Key": "empty"}),
        ),
        422,
        "COURSE_NOT_READY",
    )


def test_real_cover_extraction_updates_fields_without_version_bump(
    db: Session,
    settings: Settings,
    sample_mp4: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seeded = seed_cover_course(db)
    before_version = int(
        db.execute(
            text("SELECT version FROM courses WHERE id = :id"), {"id": seeded["courseId"]}
        ).scalar_one()
    )
    job_id = seed_media_job(
        db,
        course_id=seeded["courseId"],
        job_type="COVER_EXTRACT",
        video_id=seeded["videoId"],
        content_version=before_version,
    )
    monkeypatch.setattr(
        covers_service,
        "download_object",
        lambda *_args, destination, **_kwargs: shutil.copyfile(sample_mp4, destination),
    )

    class FakeS3:
        def __init__(self) -> None:
            self.body = b""

        def put_object(self, *, Bucket: str, Key: str, Body: bytes, ContentType: str) -> None:
            assert Bucket == "test-bucket"
            assert Key.startswith(f"covers/{seeded['courseId']}/")
            assert ContentType == "image/jpeg"
            self.body = Body

    fake = FakeS3()
    monkeypatch.setattr(covers_service, "_client", lambda _settings: fake)
    job = claim_job(db, settings)
    assert job is not None and job.id == job_id
    process_cover_job(db, settings, job)

    row = db.execute(
        text(
            "SELECT cover_status, cover_object_key, source_video_id, version FROM courses"
            " WHERE id = :course_id"
        ),
        {"course_id": seeded["courseId"]},
    ).one()
    assert row[0] == "READY"
    assert row[1].startswith(f"covers/{seeded['courseId']}/")
    assert row[2] == seeded["videoId"]
    assert int(row[3]) == before_version
    assert fake.body.startswith(b"\xff\xd8")
    assert list(Path(settings.worker_temp_dir).iterdir()) == []


def test_cover_failure_preserves_existing_ready_cover(
    db: Session,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seeded = seed_cover_course(db)
    db.execute(
        text(
            "UPDATE courses SET cover_status = 'READY', cover_object_key = 'covers/old.jpg',"
            " source_video_id = :video_id WHERE id = :course_id"
        ),
        {"video_id": seeded["videoId"], "course_id": seeded["courseId"]},
    )
    db.commit()
    job_id = seed_media_job(
        db,
        course_id=seeded["courseId"],
        job_type="COVER_EXTRACT",
        video_id=seeded["videoId"],
    )
    monkeypatch.setattr(
        covers_service,
        "download_object",
        lambda *_args, destination, **_kwargs: destination.write_bytes(b"video"),
    )
    monkeypatch.setattr(
        covers_service,
        "_extract",
        lambda *_args: (_ for _ in ()).throw(RuntimeError("failed")),
    )
    job = claim_job(db, settings)
    assert job is not None and job.id == job_id
    process_cover_job(db, settings, job)
    row = db.execute(
        text("SELECT cover_status, cover_object_key FROM courses WHERE id = :id"),
        {"id": seeded["courseId"]},
    ).one()
    assert row[0] == "READY"
    assert row[1] == "covers/old.jpg"


def test_refresh_returns_existing_running_status(actors: Any, db: Session) -> None:
    owner = actors.login(LECTURER_A)
    seeded = seed_cover_course(db, curriculum=True)
    version = int(
        db.execute(
            text("SELECT version FROM courses WHERE id = :id"), {"id": seeded["courseId"]}
        ).scalar_one()
    )
    running_job_id = seed_media_job(
        db,
        course_id=seeded["courseId"],
        job_type="COVER_EXTRACT",
        video_id=seeded["videoId"],
        status="RUNNING",
        content_version=version,
    )
    db.commit()

    data = assert_ok(
        owner.client.post(
            f"/api/v1/management/courses/{seeded['courseId']}/cover/refresh",
            headers=owner.headers({"Idempotency-Key": "running-refresh"}),
        ),
        status_code=202,
    )
    assert data == {"jobId": running_job_id, "status": "RUNNING"}


def test_refresh_creates_new_job_after_success(actors: Any, db: Session) -> None:
    owner = actors.login(LECTURER_A)
    seeded = seed_cover_course(db, curriculum=True)
    version = int(
        db.execute(
            text("SELECT version FROM courses WHERE id = :id"), {"id": seeded["courseId"]}
        ).scalar_one()
    )
    succeeded_job_id = seed_media_job(
        db,
        course_id=seeded["courseId"],
        job_type="COVER_EXTRACT",
        video_id=seeded["videoId"],
        status="SUCCEEDED",
        content_version=version,
    )
    db.commit()

    data = assert_ok(
        owner.client.post(
            f"/api/v1/management/courses/{seeded['courseId']}/cover/refresh",
            headers=owner.headers({"Idempotency-Key": "succeeded-refresh"}),
        ),
        status_code=202,
    )
    assert data["status"] == "PENDING"
    assert data["jobId"] != succeeded_job_id
    assert (
        db.execute(
            text("SELECT status FROM media_jobs WHERE id = :id"), {"id": succeeded_job_id}
        ).scalar_one()
        == "SUCCEEDED"
    )


def test_refresh_creates_new_job_after_terminal_failure(actors: Any, db: Session) -> None:
    """D-045 M7：终态 FAILED 封面任务不得阻塞刷新，也不得伪装成 PENDING 返回。"""
    owner = actors.login(LECTURER_A)
    seeded = seed_cover_course(db, curriculum=True)
    version = int(
        db.execute(
            text("SELECT version FROM courses WHERE id = :id"), {"id": seeded["courseId"]}
        ).scalar_one()
    )
    failed_job_id = seed_media_job(
        db,
        course_id=seeded["courseId"],
        job_type="COVER_EXTRACT",
        video_id=seeded["videoId"],
        status="FAILED",
        content_version=version,
    )
    db.commit()
    path = f"/api/v1/management/courses/{seeded['courseId']}/cover/refresh"

    data = assert_ok(
        owner.client.post(path, headers=owner.headers({"Idempotency-Key": "failed-refresh"})),
        status_code=202,
    )
    assert data["status"] == "PENDING"
    assert data["jobId"] != failed_job_id
    statuses = db.execute(
        text("SELECT status FROM media_jobs WHERE id = :id"), {"id": data["jobId"]}
    ).scalar_one()
    assert statuses == "PENDING"
    failed = db.execute(
        text("SELECT status FROM media_jobs WHERE id = :id"), {"id": failed_job_id}
    ).scalar_one()
    assert failed == "FAILED"


def test_refresh_offline_course_cover_requires_administrator(actors: Any, db: Session) -> None:
    """AUD-P1-02：OFFLINE 课程封面刷新仅管理员可操作，讲师返回 403。"""
    owner = actors.login(LECTURER_A)
    admin = actors.login(ADMIN)
    seeded = seed_cover_course(db, status="OFFLINE", curriculum=True)
    path = f"/api/v1/management/courses/{seeded['courseId']}/cover/refresh"

    assert_error(
        owner.client.post(path, headers=owner.headers({"Idempotency-Key": "offline-owner"})),
        403,
        "FORBIDDEN",
    )
    ok_data = assert_ok(
        admin.client.post(path, headers=admin.headers({"Idempotency-Key": "offline-admin"})),
        status_code=202,
    )
    assert ok_data["status"] == "PENDING"


def test_cover_job_ignores_stale_lease_attempt_before_updating_course(
    db: Session,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AUD-P2-01：封面任务租约过期并被重领后，旧 Worker 不得覆盖 courses 新封面。"""
    seeded = seed_cover_course(db)
    db.execute(
        text(
            "UPDATE courses SET cover_status = 'READY', cover_object_key = 'covers/newer.jpg',"
            " source_video_id = :video_id WHERE id = :course_id"
        ),
        {"video_id": seeded["videoId"], "course_id": seeded["courseId"]},
    )
    db.commit()
    job_id = seed_media_job(
        db,
        course_id=seeded["courseId"],
        job_type="COVER_EXTRACT",
        video_id=seeded["videoId"],
    )
    job = claim_job(db, settings)
    assert job is not None and job.id == job_id

    def simulate_lease_takeover(*_args: Any, destination: Path, **_kwargs: Any) -> None:
        destination.write_bytes(b"video")
        # 模拟租约到期后被另一个 Worker 重新领取（attempt_count 递增）。
        db.execute(
            text("UPDATE media_jobs SET attempt_count = attempt_count + 1 WHERE id = :id"),
            {"id": job_id},
        )
        db.commit()

    class FakeS3:
        def put_object(self, **_kwargs: Any) -> None:
            return None

    monkeypatch.setattr(covers_service, "download_object", simulate_lease_takeover)
    monkeypatch.setattr(covers_service, "_extract", lambda _src, dst: dst.write_bytes(b"\xff\xd8"))
    monkeypatch.setattr(covers_service, "_client", lambda _settings: FakeS3())

    process_cover_job(db, settings, job)

    cover_key = db.execute(
        text("SELECT cover_object_key FROM courses WHERE id = :id"),
        {"id": seeded["courseId"]},
    ).scalar_one()
    assert cover_key == "covers/newer.jpg"
