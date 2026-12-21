"""P0-08E 学习辅助生成、六态读取、来源与敏感阻断测试。"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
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
from app.services.media_cleanup import schedule_refresh_jobs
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


def response_context(response: httpx.Response):
    @contextmanager
    def opened():
        try:
            yield response
        finally:
            response.close()

    return opened()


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
            " VALUES (:course_id, 'READY', '摘要', :questions, :version, UTC_TIMESTAMP(6), 0)"
        ),
        {
            "course_id": seeded["courseId"],
            "version": seeded["version"],
            "questions": json.dumps(questions, ensure_ascii=False),
        },
    )
    db.commit()
    data = assert_ok(employee.client.get(f"/api/v1/courses/{seeded['courseId']}/learning-assist"))
    assert data["status"] == "READY"
    assert data["summary"] == "摘要"
    assert data["questions"][0]["source"]["videoId"] == seeded["videoId"]
    assert "startSec" not in data["questions"][0]["source"]
    assert "endSec" not in data["questions"][0]["source"]
    assert data["disclaimer"] == "AI 生成内容仅供参考"
    assert data["generatedAt"].endswith("Z")


def test_api_skips_malformed_predefined_questions(actors: Any, db: Session) -> None:
    """持久化 JSON 缺字段时跳过该条，读取接口不得整体 500。"""
    employee = actors.login(EMPLOYEE)
    seeded = seed_assist_course(db)
    source = {
        "chapterId": seeded["chapterId"],
        "videoId": seeded["videoId"],
        "title": "第一章",
    }
    questions = [
        {"question": "缺 id", "answer": "答案", "source": source},
        {"id": "q-2", "question": "缺标题", "answer": "答案",
         "source": {"chapterId": seeded["chapterId"], "videoId": seeded["videoId"]}},
        {"id": "q-3", "question": "缺答案", "source": source},
        {"id": "q-4", "question": "正常", "answer": "答案", "source": source},
    ]
    db.execute(
        text(
            "INSERT INTO learning_assist_contents"
            " (course_id, status, summary, predefined_qa_json, source_version,"
            "  generated_at, version)"
            " VALUES (:course_id, 'READY', '摘要', :questions, :version, UTC_TIMESTAMP(6), 0)"
        ),
        {
            "course_id": seeded["courseId"],
            "version": seeded["version"],
            "questions": json.dumps(questions, ensure_ascii=False),
        },
    )
    db.commit()
    data = assert_ok(employee.client.get(f"/api/v1/courses/{seeded['courseId']}/learning-assist"))
    assert data["status"] == "READY"
    assert data["summary"] == "摘要"
    assert [item["id"] for item in data["questions"]] == ["q-4"]


def test_api_returns_optional_source_timestamps(actors: Any, db: Session) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_assist_course(db)
    questions = [
        {
            "id": "question-timestamped",
            "question": "重点是什么？",
            "answer": "重点内容。",
            "source": {
                "chapterId": seeded["chapterId"],
                "videoId": seeded["videoId"],
                "title": "第一章",
                "startSec": 1.25,
                "endSec": 4.5,
            },
        }
    ]
    db.execute(
        text(
            "INSERT INTO learning_assist_contents"
            " (course_id, status, summary, predefined_qa_json, source_version, generated_at)"
            " VALUES (:course_id, 'READY', '摘要', :questions, :version, UTC_TIMESTAMP(6))"
        ),
        {
            "course_id": seeded["courseId"],
            "version": seeded["version"],
            "questions": json.dumps(questions, ensure_ascii=False),
        },
    )
    db.commit()

    data = assert_ok(employee.client.get(f"/api/v1/courses/{seeded['courseId']}/learning-assist"))
    source = data["questions"][0]["source"]
    assert source["startSec"] == 1.25
    assert source["endSec"] == 4.5


def test_api_drops_source_timestamps_beyond_video_duration(actors: Any, db: Session) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_assist_course(db)
    questions = [
        {
            "id": "question-out-of-range",
            "question": "越界时间戳",
            "answer": "不应返回越界时间。",
            "source": {
                "chapterId": seeded["chapterId"],
                "videoId": seeded["videoId"],
                "title": "第一章",
                "startSec": 599.0,
                "endSec": 601.0,
            },
        }
    ]
    db.execute(
        text(
            "INSERT INTO learning_assist_contents"
            " (course_id, status, summary, predefined_qa_json, source_version, generated_at)"
            " VALUES (:course_id, 'READY', '摘要', :questions, :version, UTC_TIMESTAMP(6))"
        ),
        {
            "course_id": seeded["courseId"],
            "version": seeded["version"],
            "questions": json.dumps(questions, ensure_ascii=False),
        },
    )
    db.commit()

    data = assert_ok(employee.client.get(f"/api/v1/courses/{seeded['courseId']}/learning-assist"))
    source = data["questions"][0]["source"]
    assert "startSec" not in source
    assert "endSec" not in source


def test_api_hides_content_from_older_source_version(actors: Any, db: Session) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_assist_course(db)
    db.execute(
        text(
            "INSERT INTO learning_assist_contents"
            " (course_id, status, summary, predefined_qa_json, source_version, generated_at)"
            " VALUES (:course_id, 'READY', '旧摘要', '[]', 0, UTC_TIMESTAMP(6))"
        ),
        {"course_id": seeded["courseId"]},
    )
    db.commit()

    data = assert_ok(employee.client.get(f"/api/v1/courses/{seeded['courseId']}/learning-assist"))
    assert data["status"] == "PENDING"
    assert data["summary"] is None
    assert data["questions"] == []


def test_refresh_invalidates_old_qa_before_new_worker_starts(actors: Any, db: Session) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_assist_course(db)
    db.execute(
        text(
            "INSERT INTO learning_assist_contents"
            " (course_id, status, summary, predefined_qa_json, source_version, generated_at)"
            " VALUES (:course_id, 'READY', '旧摘要', :questions, 0, UTC_TIMESTAMP(6))"
        ),
        {
            "course_id": seeded["courseId"],
            "questions": json.dumps(
                [
                    {
                        "id": "old-question",
                        "question": "旧问题",
                        "answer": "旧答案",
                        "source": {
                            "chapterId": seeded["chapterId"],
                            "videoId": seeded["videoId"],
                            "title": "第一章",
                        },
                    }
                ],
                ensure_ascii=False,
            ),
        },
    )
    db.commit()

    schedule_refresh_jobs(db, seeded["courseId"])
    db.commit()
    row = db.execute(
        text(
            "SELECT status, summary, predefined_qa_json, source_version"
            " FROM learning_assist_contents WHERE course_id = :course_id"
        ),
        {"course_id": seeded["courseId"]},
    ).one()
    assert row[0] == "PENDING"
    assert row[1] is None and row[2] is None
    assert int(row[3]) > 0
    data = assert_ok(employee.client.get(f"/api/v1/courses/{seeded['courseId']}/learning-assist"))
    assert data["status"] == "PENDING"
    assert data["questions"] == []


def test_stale_assistance_job_does_not_generate_or_overwrite_content(
    db: Session,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seeded = seed_assist_course(db)
    job_id = seed_media_job(
        db,
        course_id=seeded["courseId"],
        job_type="LEARNING_ASSIST",
        content_version=0,
    )
    monkeypatch.setattr(
        assistance_service,
        "generate_assistance",
        lambda *_args: (_ for _ in ()).throw(AssertionError("must not call provider")),
    )
    job = claim_job(db, settings)
    assert job is not None and job.id == job_id

    process_assistance_job(db, settings, job)

    assert tuple(
        db.execute(
            text("SELECT status, last_error FROM media_jobs WHERE id = :job_id"),
            {"job_id": job_id},
        ).one()
    ) == ("FAILED", "STALE_SOURCE_VERSION")
    assert table_count(db, "learning_assist_contents") == 0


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
        content_version=seeded["version"],
    )
    transcript = json.dumps(
        {
            "segments": [
                {"text": "第一章介绍核心内容。", "startSec": 0, "endSec": 4.5},
            ]
        },
        ensure_ascii=False,
    ).encode()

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
            questions=[
                ai_provider.GeneratedQuestion("核心内容？", "核心内容。", 0, 0.0, 4.5)
            ],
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
    summary_payload = json.loads(fake.summary)
    assert summary_payload["questions"][0]["source"]["startSec"] == 0.0
    assert summary_payload["questions"][0]["source"]["endSec"] == 4.5
    assert table_count(db, "ai_question_logs") == 0


def test_worker_failure_marks_assist_failed_only(
    db: Session,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seeded = seed_assist_course(db)
    job_id = seed_media_job(
        db,
        course_id=seeded["courseId"],
        job_type="LEARNING_ASSIST",
        content_version=seeded["version"],
    )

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
    job_id = seed_media_job(
        db,
        course_id=seeded["courseId"],
        job_type="LEARNING_ASSIST",
        content_version=seeded["version"],
    )
    provider_called = False

    class FakeS3:
        def get_object(self, *, Bucket: str, Key: str):
            raise ClientError({"Error": {"Code": "NoSuchKey", "Message": "not ready"}}, "GetObject")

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
        db.execute(
            text("SELECT status FROM media_jobs WHERE id = :job_id"), {"job_id": job_id}
        ).scalar_one()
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
    job_id = seed_media_job(
        db,
        course_id=seeded["courseId"],
        job_type="LEARNING_ASSIST",
        content_version=seeded["version"],
    )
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


def test_ai_adapter_streams_with_a_hard_response_limit(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class StreamResponse:
        status_code = 200
        headers = {}

        def __init__(self) -> None:
            self.closed = False
            self.chunk_sizes: list[int] = []

        def iter_bytes(self, *, chunk_size: int):
            self.chunk_sizes.append(chunk_size)
            yield b"12345678"
            yield b"abcdefgh"

        def close(self) -> None:
            self.closed = True

    response = StreamResponse()
    monkeypatch.setattr(ai_provider, "MAX_RESPONSE_BYTES", 10)
    monkeypatch.setattr(
        ai_provider.httpx,
        "stream",
        lambda *_args, **_kwargs: response_context(response),
    )

    with pytest.raises(ai_provider.AIError, match="AI_INVALID_RESPONSE"):
        ai_provider.generate_assistance(
            "转写",
            [{"chapterId": "ch", "videoId": "v", "title": "章节"}],
            settings,
        )
    assert response.closed is True
    assert response.chunk_sizes == [8 * 1024]


def test_chunk_transcript_segments_limits_characters_and_time() -> None:
    by_chars = ai_provider.chunk_transcript_segments(
        [
            {"sourceIndex": 0, "text": "一二三"},
            {"sourceIndex": 0, "text": "四五六"},
        ],
        max_chars=4,
    )
    assert [[item["text"] for item in chunk] for chunk in by_chars] == [["一二三"], ["四五六"]]

    by_time = ai_provider.chunk_transcript_segments(
        [
            {"sourceIndex": 0, "text": "前半", "startSec": 0, "endSec": 1},
            {"sourceIndex": 0, "text": "后半", "startSec": 1, "endSec": 2},
        ],
        max_chars=100,
        max_seconds=1.5,
    )
    assert len(by_time) == 2

    split = ai_provider.chunk_transcript_segments(
        [{"sourceIndex": 0, "text": "一二三四五", "startSec": 0, "endSec": 10}],
        max_chars=2,
        max_seconds=3,
    )
    assert all(len(str(item["text"])) <= 2 for chunk in split for item in chunk)
    assert all(
        float(item["endSec"]) - float(item["startSec"]) <= 3
        for chunk in split
        for item in chunk
    )


def test_ai_adapter_parses_fenced_json_and_drops_fabricated_timestamps(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    chunk_content = """```json
    {"summary":"分块摘要","questions":[
      {"question":"有效","answer":"答案","sourceIndex":0,"startSec":0,"endSec":4.5},
      {"question":"伪造时间","answer":"答案","sourceIndex":0,"startSec":99,"endSec":100}
    ]}
    ```"""
    calls = 0

    def fake_chat(prompt: str, user_content: str, _settings: Settings) -> str:
        nonlocal calls
        calls += 1
        assert "test-key" not in prompt + user_content
        if calls == 1:
            return chunk_content
        raise ai_provider.AIError("AI_PROVIDER_FAILED")

    monkeypatch.setattr(ai_provider, "_chat_content", fake_chat)
    result = ai_provider.generate_assistance(
        [{"sourceIndex": 0, "text": "课程内容", "startSec": 0, "endSec": 4.5}],
        [{"chapterId": "ch", "videoId": "v", "title": "第一章"}],
        settings,
    )

    assert calls == 2
    assert result.summary == "分块摘要"
    assert result.questions[0].start_sec == 0.0
    assert result.questions[0].end_sec == 4.5
    assert result.questions[1].start_sec is None
    assert result.questions[1].end_sec is None


def test_ai_adapter_global_merge_rejects_unlisted_timestamps(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    responses = iter(
        [
            json.dumps(
                {
                    "summary": "分块摘要",
                    "questions": [
                        {
                            "question": "重点",
                            "answer": "答案",
                            "sourceIndex": 0,
                            "startSec": 1,
                            "endSec": 2,
                        }
                    ],
                }
            ),
            json.dumps(
                {
                    "summary": "全局摘要",
                    "questions": [
                        {
                            "question": "归并重点",
                            "answer": "答案",
                            "sourceIndex": 0,
                            "startSec": 8,
                            "endSec": 9,
                        }
                    ],
                }
            ),
        ]
    )
    monkeypatch.setattr(ai_provider, "_chat_content", lambda *_args: next(responses))

    result = ai_provider.generate_assistance(
        [{"sourceIndex": 0, "text": "课程内容", "startSec": 0, "endSec": 4.5}],
        [{"chapterId": "ch", "videoId": "v", "title": "第一章"}],
        settings,
    )

    assert result.summary == "全局摘要"
    assert result.questions[0].start_sec is None
    assert result.questions[0].end_sec is None


def test_ai_adapter_uses_configured_model_url_and_key(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    content = json.dumps({"summary": "摘要", "questions": []})
    requests: list[dict[str, Any]] = []

    def stream(method: str, url: str, **kwargs: Any):
        requests.append({"method": method, "url": url, **kwargs})
        return response_context(
            httpx.Response(
                200,
                json={"choices": [{"message": {"content": content}}]},
                request=httpx.Request(method, url),
            )
        )

    monkeypatch.setattr(ai_provider.httpx, "stream", stream)
    result = ai_provider.generate_assistance(
        "转写",
        [{"chapterId": "ch", "videoId": "v", "title": "第一章"}],
        settings,
    )

    assert result.summary == "摘要"
    assert len(requests) == 2
    assert all(item["url"] == "https://ai.example.test/v1/chat/completions" for item in requests)
    assert all(item["json"]["model"] == "test-model" for item in requests)
    assert all(item["headers"]["Authorization"] == "Bearer test-key" for item in requests)
    assert "test-key" not in json.dumps([item["json"] for item in requests])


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
            200 if calls >= 2 else 429,
            json={"choices": [{"message": {"content": content}}]},
            request=httpx.Request("POST", "https://ai.example.test/v1/chat/completions"),
        )

    def stream(_method: str, url: str, **kwargs: Any):
        return response_context(response(url, **kwargs))

    monkeypatch.setattr(ai_provider.httpx, "stream", stream)
    result = ai_provider.generate_assistance("转写", sources, settings)
    assert result.summary == "摘要" and result.questions[0].source_index == 0
    assert calls == 3

    monkeypatch.setattr(
        ai_provider.httpx,
        "stream",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(httpx.ReadTimeout("timeout")),
    )
    with pytest.raises(ai_provider.AIError):
        ai_provider.generate_assistance("转写", sources, settings)
