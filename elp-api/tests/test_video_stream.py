"""视频流 API 鉴权、Range 响应与预览隔离测试。"""

from __future__ import annotations

from collections.abc import Iterator
from io import BytesIO
from typing import Any

import pytest
from botocore.response import StreamingBody
from fastapi import FastAPI
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.api.v1 import video_stream as stream_api
from app.services.video_stream import RangeNotSatisfiable, VideoStream
from tests.test_courses_support import (
    ADMIN,
    EMPLOYEE,
    LECTURER_A,
    LECTURER_B,
    ActorFactory,
    actor_factory,
    anonymous_client,
    assert_error,
    build_application,
    isolated_database,
    isolated_engine,
    learning_table_counts,
    seed_category,
    seed_course,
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


def seed_course_for_stream(
    db: Session, *, lecturer: str = LECTURER_A, status: str = "PUBLISHED"
) -> dict[str, Any]:
    return seed_course(
        db,
        lecturer_id=user_id_of(db, lecturer),
        category_id=seed_category(db),
        status=status,
        with_curriculum=True,
    )


def learning_path(course_id: str, video_id: str) -> str:
    return f"/api/v1/courses/{course_id}/videos/{video_id}/stream"


def preview_path(course_id: str, video_id: str) -> str:
    return f"/api/v1/management/courses/{course_id}/videos/{video_id}/preview-stream"


def test_learning_stream_returns_binary_range_response(
    actors: Any, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_course_for_stream(db)
    payload = b"abc"
    monkeypatch.setattr(
        stream_api,
        "open_video_stream",
        lambda *_args, **_kwargs: VideoStream(
            body=StreamingBody(BytesIO(payload), len(payload)),
            status_code=206,
            headers={
                "Accept-Ranges": "bytes",
                "Content-Length": "3",
                "Content-Range": "bytes 0-2/10",
                "Content-Type": "video/mp4",
                "ETag": '"video-etag"',
                "Cache-Control": "private, no-cache",
            },
        ),
    )

    response = employee.client.get(
        learning_path(seeded["courseId"], seeded["videoId"]),
        headers={"Range": "bytes=0-2"},
    )
    assert response.status_code == 206
    assert response.content == payload
    assert response.headers["content-range"] == "bytes 0-2/10"
    assert response.headers["accept-ranges"] == "bytes"
    assert response.headers["cache-control"] == "private, no-cache"


def test_nonpublished_course_returns_404_without_reading_object(
    actors: Any, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_course_for_stream(db, status="DRAFT")
    monkeypatch.setattr(
        stream_api,
        "open_video_stream",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("must not read")),
    )

    response = employee.client.get(learning_path(seeded["courseId"], seeded["videoId"]))
    assert_error(response, 404, "COURSE_NOT_FOUND")
    assert response.content


def test_admin_without_learner_permission_cannot_stream(
    actors: Any, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    admin = actors.login(ADMIN)
    seeded = seed_course_for_stream(db)
    monkeypatch.setattr(
        stream_api,
        "open_video_stream",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("must not read")),
    )

    response = admin.client.get(learning_path(seeded["courseId"], seeded["videoId"]))
    assert_error(response, 403, "FORBIDDEN")


def test_preview_stream_allows_owner_and_does_not_write_learning_data(
    actors: Any, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = actors.login(LECTURER_A)
    seeded = seed_course_for_stream(db, status="DRAFT")
    before = learning_table_counts(db)
    payload = b"preview"
    monkeypatch.setattr(
        stream_api,
        "open_video_stream",
        lambda *_args, **_kwargs: VideoStream(
            body=StreamingBody(BytesIO(payload), len(payload)),
            status_code=200,
            headers={
                "Accept-Ranges": "bytes",
                "Content-Length": str(len(payload)),
                "Content-Type": "video/mp4",
                "ETag": '"preview-etag"',
                "Cache-Control": "private, no-cache",
            },
        ),
    )

    response = owner.client.get(preview_path(seeded["courseId"], seeded["videoId"]))
    assert response.status_code == 200
    assert response.content == payload
    assert learning_table_counts(db) == before


def test_other_lecturer_cannot_preview_hidden_course(
    actors: Any, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    other = actors.login(LECTURER_B)
    seeded = seed_course_for_stream(db, status="DRAFT")
    monkeypatch.setattr(
        stream_api,
        "open_video_stream",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("must not read")),
    )

    response = other.client.get(preview_path(seeded["courseId"], seeded["videoId"]))
    assert_error(response, 404, "COURSE_NOT_FOUND")


def test_disabled_video_is_not_streamable(
    actors: Any, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = actors.login(LECTURER_A)
    seeded = seed_course_for_stream(db, status="DRAFT")
    db.execute(
        text("UPDATE videos SET enabled = 0 WHERE id = :video_id"),
        {"video_id": seeded["videoId"]},
    )
    db.commit()
    monkeypatch.setattr(
        stream_api,
        "open_video_stream",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("must not read")),
    )

    response = owner.client.get(preview_path(seeded["courseId"], seeded["videoId"]))
    assert_error(response, 404, "NOT_FOUND")


def test_invalid_range_returns_416_json_without_video_bytes(
    actors: Any, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_course_for_stream(db)
    monkeypatch.setattr(
        stream_api,
        "open_video_stream",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RangeNotSatisfiable(10)),
    )

    response = employee.client.get(
        learning_path(seeded["courseId"], seeded["videoId"]),
        headers={"Range": "bytes=10-"},
    )
    assert response.status_code == 416
    assert response.json()["code"] == "RANGE_NOT_SATISFIABLE"
    assert response.headers["x-request-id"]
    assert response.headers["content-range"] == "bytes */10"
    assert response.headers["cache-control"] == "private, no-cache"
    assert response.headers["content-type"].startswith("application/json")


def test_unauthenticated_stream_returns_no_video_bytes(client: Any, db: Session) -> None:
    seeded = seed_course_for_stream(db)
    response = client.get(learning_path(seeded["courseId"], seeded["videoId"]))
    assert_error(response, 401, "UNAUTHENTICATED")
    assert response.headers["content-type"].startswith("application/json")
