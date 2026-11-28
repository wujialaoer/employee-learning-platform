"""P0-08E 学习辅助生成、六态读取、来源与敏感阻断测试。"""

from __future__ import annotations

import json
from collections.abc import Iterator
from io import BytesIO
from pathlib import Path
from typing import Any

import httpx
import pytest
from botocore.client import ClientError
from fastapi import FastAPI
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.services.media import assistance as assistance_service
from app.services.media.assistance import process_assistance_job
from app.services.media_queue import claim_job
from app.services.providers import ai as ai_provider
from tests.test_courses_support import (
    EMPLOYEE,
    LECTURER_A,
    ActorFactory,
    actor_factory,
    assert_ok,
    build_application,
    isolated_database,
    isolated_engine,
    seed_category,
    seed_course,
    seed_media_job,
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
    return build_application(database)


@pytest.fixture
def actors(application: FastAPI) -> Iterator[ActorFactory]:
    with actor_factory(application) as factory:
        yield factory


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        app_env="test",
        worker_temp_dir=str(tmp_path / "worker"),
        ai_enabled=True,
        ai_base_url="https://ai.example.test/v1",
        ai_api_key="test-key",
        ai_model="test-model",
        ai_timeout_seconds=1,
        minio_bucket="test-bucket",
        minio_access_key="test-access",
        minio_secret_key="test-secret",
    )


def seed_assist_course(db: Session, *, sensitivity: str = "NORMAL") -> dict[str, Any]:
    return seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=seed_category(db, name=f"学习辅助-{sensitivity}"),
        sensitivity=sensitivity,
        status="PUBLISHED",
    )


def test_api_returns_pending_and_sensitive_disabled(actors: Any, db: Session) -> None:
    employee = actors.login(EMPLOYEE)
    normal = seed_assist_course(db)
    data = assert_ok(employee.client.get(f"/api/v1/courses/{normal['courseId']}/learning-assist"))
    assert data["status"] == "PENDING"
    assert data["summary"] is None

    sensitive = seed_assist_course(db, sensitivity="SENSITIVE")
    disabled = assert_ok(
        employee.client.get(f"/api/v1/courses/{sensitive['courseId']}/learning-assist")
    )
    assert disabled == {
        "courseId": sensitive["courseId"],
        "status": "DISABLED",
        "summary": None,
        "questions": [],
        "disclaimer": None,
        "generatedAt": None,
    }
    assert table_count(db, "learning_assist_contents") == 0
    assert table_count(db, "ai_question_logs") == 0


def test_api_returns_ready_content_with_sources_and_disclaimer(actors: Any, db: Session) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_assist_course(db)
    questions = [
        {
            "id": "question-1",
            "question": "核心内容是什么？",
            "answer": "核心内容。",
            "source": {
                "chapterId": seeded["chapterId"],
                "videoId": seeded["videoId"],
                "title": "第一章",
            },
        }
    ]
    db.execute(
        text(
            "INSERT INTO learning_assist_contents"
            " (course_id, status, summary, predefined_qa_json, source_version,"
            "  generated_at, version)"
            " VALUES (:course_id, 'READY', '摘要', :questions, 1, UTC_TIMESTAMP(6), 0)"
        ),
        {"course_id": seeded["courseId"], "questions": json.dumps(questions, ensure_ascii=False)},
    )
    db.commit()
    data = assert_ok(employee.client.get(f"/api/v1/courses/{seeded['courseId']}/learning-assist"))
    assert data["status"] == "READY"
    assert data["summary"] == "摘要"
    assert data["questions"][0]["source"]["videoId"] == seeded["videoId"]
    assert data["disclaimer"] == "AI 生成内容仅供参考"
    assert data["generatedAt"].endswith("Z")


def test_worker_generates_content_and_never_changes_ready_video(
    db: Session,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seeded = seed_assist_course(db)
    job_id = seed_media_job(
        db,
        course_id=seeded["courseId"],
        job_type="LEARNING_ASSIST",
    )
    transcript = json.dumps({"segments": ["第一章介绍核心内容。"]}, ensure_ascii=False).encode()

    class FakeS3:
        def __init__(self) -> None:
            self.summary = b""

        def get_object(self, *, Bucket: str, Key: str):
            assert Key == f"derived/{seeded['courseId']}/{seeded['videoId']}/transcript.json"
            return {"Body": BytesIO(transcript)}

        def put_object(self, *, Bucket: str, Key: str, Body: bytes, ContentType: str) -> None:
            assert Key == f"derived/{seeded['courseId']}/summary.json"
            self.summary = Body

    fake = FakeS3()
    monkeypatch.setattr(assistance_service, "_client", lambda _settings: fake)
    monkeypatch.setattr(
        assistance_service,
        "generate_assistance",
        lambda *_args: ai_provider.GeneratedAssistance(
            summary="课程摘要",
            questions=[ai_provider.GeneratedQuestion("核心内容？", "核心内容。", 0)],
        ),
    )
    job = claim_job(db, settings)
    assert job is not None and job.id == job_id
    process_assistance_job(db, settings, job)

    row = db.execute(
        text("SELECT status, summary FROM learning_assist_contents WHERE course_id = :course_id"),
        {"course_id": seeded["courseId"]},
    ).one()
    assert row[0] == "READY" and row[1] == "课程摘要"
    assert (
        db.execute(
            text("SELECT status FROM videos WHERE id = :video_id"), {"video_id": seeded["videoId"]}
        ).scalar_one()
        == "READY"
    )
    assert json.loads(fake.summary)["disclaimer"] == "AI 生成内容仅供参考"
    assert table_count(db, "ai_question_logs") == 0


def test_worker_failure_marks_assist_failed_only(
    db: Session,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seeded = seed_assist_course(db)
    job_id = seed_media_job(db, course_id=seeded["courseId"], job_type="LEARNING_ASSIST")

    class FakeS3:
        def get_object(self, **_kwargs):
            return {"Body": BytesIO(json.dumps({"segments": ["转写"]}).encode())}

    monkeypatch.setattr(assistance_service, "_client", lambda _settings: FakeS3())
    monkeypatch.setattr(
        assistance_service,
        "generate_assistance",
        lambda *_args: (_ for _ in ()).throw(ai_provider.AIUnavailable("AI_DISABLED")),
    )
    job = claim_job(db, settings)
    assert job is not None and job.id == job_id
    process_assistance_job(db, settings, job)
    assert (
        db.execute(
            text("SELECT status FROM learning_assist_contents WHERE course_id = :course_id"),
            {"course_id": seeded["courseId"]},
        ).scalar_one()
        == "FAILED"
    )
    assert (
        db.execute(
            text("SELECT status FROM videos WHERE id = :video_id"), {"video_id": seeded["videoId"]}
        ).scalar_one()
        == "READY"
    )


def test_missing_transcript_keeps_assist_pending_and_job_retryable(
    db: Session,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seeded = seed_assist_course(db)
    job_id = seed_media_job(db, course_id=seeded["courseId"], job_type="LEARNING_ASSIST")
    provider_called = False

    class FakeS3:
        def get_object(self, *, Bucket: str, Key: str):
            raise ClientError(
                {"Error": {"Code": "NoSuchKey", "Message": "not ready"}}, "GetObject"
            )

    def forbidden_provider(*_args):
        nonlocal provider_called
        provider_called = True
        raise AssertionError("must not call")

    monkeypatch.setattr(assistance_service, "_client", lambda _settings: FakeS3())
    monkeypatch.setattr(assistance_service, "generate_assistance", forbidden_provider)
    job = claim_job(db, settings)
    assert job is not None and job.id == job_id
    process_assistance_job(db, settings, job)

    assert provider_called is False
    assert (
        db.execute(
            text("SELECT status FROM learning_assist_contents WHERE course_id = :course_id"),
            {"course_id": seeded["courseId"]},
        ).scalar_one()
        == "PENDING"
    )
    assert (
        db.execute(text("SELECT status FROM media_jobs WHERE id = :job_id"), {"job_id": job_id})
        .scalar_one()
        == "RETRY_WAIT"
    )
    assert (
        db.execute(
            text("SELECT status FROM videos WHERE id = :video_id"),
            {"video_id": seeded["videoId"]},
        ).scalar_one()
        == "READY"
    )


def test_sensitive_worker_is_blocked_before_external_calls(
    db: Session,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seeded = seed_assist_course(db)
    job_id = seed_media_job(db, course_id=seeded["courseId"], job_type="LEARNING_ASSIST")
    monkeypatch.setattr(assistance_service, "is_sensitive_job", lambda *_args: True)
    monkeypatch.setattr(
        assistance_service,
        "generate_assistance",
        lambda *_args: (_ for _ in ()).throw(AssertionError("must not call")),
    )
    job = claim_job(db, settings)
    assert job is not None and job.id == job_id
    process_assistance_job(db, settings, job)
    assert (
        db.execute(
            text("SELECT status FROM media_jobs WHERE id = :job_id"), {"job_id": job_id}
        ).scalar_one()
        == "FAILED"
    )
    assert table_count(db, "ai_question_logs") == 0


def test_ai_adapter_success_rate_limit_and_timeout(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sources = [{"chapterId": "ch", "videoId": "v", "title": "第一章"}]
    content = json.dumps(
        {"summary": "摘要", "questions": [{"question": "问题", "answer": "答案", "sourceIndex": 0}]}
    )
    monkeypatch.setattr(ai_provider.time, "sleep", lambda _seconds: None)
    calls = 0

    def response(*_args, **_kwargs):
        nonlocal calls
        calls += 1
        return httpx.Response(
            200 if calls == 2 else 429,
            json={"choices": [{"message": {"content": content}}]},
            request=httpx.Request("POST", "https://ai.example.test/v1/chat/completions"),
        )

    monkeypatch.setattr(ai_provider.httpx, "post", response)
    result = ai_provider.generate_assistance("转写", sources, settings)
    assert result.summary == "摘要" and result.questions[0].source_index == 0
    assert calls == 2

    monkeypatch.setattr(
        ai_provider.httpx,
        "post",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(httpx.ReadTimeout("timeout")),
    )
    with pytest.raises(ai_provider.AIError):
        ai_provider.generate_assistance("转写", sources, settings)
