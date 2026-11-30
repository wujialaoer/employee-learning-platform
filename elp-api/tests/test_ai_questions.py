"""P1-01 实时问答：课程隔离、敏感阻断、降级、限流与脱敏日志。"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import pytest
from botocore.client import ClientError
from botocore.response import StreamingBody
from fastapi import FastAPI
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.api.v1 import video_stream as stream_api
from app.core.config import Settings
from app.core.security import utc_now
from app.services import ai_questions as question_service
from app.services.ai_questions import ai_question_rate_limiter
from app.services.providers import ai as ai_provider
from app.services.video_stream import VideoStream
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
    reload,
    seed_category,
    seed_course,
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
def settings(tmp_path: Path) -> Settings:
    return Settings(
        app_env="test",
        worker_temp_dir=str(tmp_path / "worker"),
        ai_enabled=True,
        ai_base_url="https://ai.example.test/v1",
        ai_api_key="test-ai-secret-key",
        ai_model="test-model",
        ai_timeout_seconds=1,
        minio_bucket="test-bucket",
        minio_access_key="test-access",
        minio_secret_key="test-secret",
    )


@pytest.fixture
def application(database: sessionmaker[Session], settings: Settings) -> FastAPI:
    app = build_application(database)
    app.state.settings = settings
    return app


@pytest.fixture
def actors(application: FastAPI) -> Iterator[ActorFactory]:
    with actor_factory(application) as factory:
        yield factory


@pytest.fixture(autouse=True)
def clear_question_rate_limit() -> Iterator[None]:
    ai_question_rate_limiter.clear()
    yield
    ai_question_rate_limiter.clear()


class FakeObjectStore:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.read_keys: list[str] = []

    def add_transcript(
        self,
        course_id: str,
        video_id: str,
        segments: list[Any],
    ) -> None:
        self.objects[f"derived/{course_id}/{video_id}/transcript.json"] = json.dumps(
            {"courseId": course_id, "videoId": video_id, "segments": segments},
            ensure_ascii=False,
        ).encode()

    def get_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
        assert Bucket == "test-bucket"
        self.read_keys.append(Key)
        if Key not in self.objects:
            raise ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
        return {"Body": BytesIO(self.objects[Key])}


@pytest.fixture
def object_store(monkeypatch: pytest.MonkeyPatch) -> FakeObjectStore:
    store = FakeObjectStore()
    monkeypatch.setattr(question_service, "_client", lambda _settings: store)
    return store


def seed_published(
    db: Session,
    *,
    title: str = "实时问答课程",
    sensitivity: str = "NORMAL",
    lecturer: str = LECTURER_A,
) -> dict[str, Any]:
    return seed_course(
        db,
        lecturer_id=user_id_of(db, lecturer),
        category_id=seed_category(db, name=f"AI 分类-{uuid4()}"),
        title=title,
        summary=f"{title}摘要",
        sensitivity=sensitivity,
        status="PUBLISHED",
    )


def seed_predefined(db: Session, seeded: dict[str, Any], question: str, answer: str) -> None:
    payload = [
        {
            "id": str(uuid4()),
            "question": question,
            "answer": answer,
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
            " (course_id, status, summary, predefined_qa_json, source_version, generated_at)"
            " VALUES (:course_id, 'READY', '课程摘要', :questions, :version, UTC_TIMESTAMP(6))"
        ),
        {
            "course_id": seeded["courseId"],
            "version": seeded["version"],
            "questions": json.dumps(payload, ensure_ascii=False),
        },
    )
    db.commit()


def question_path(course_id: str) -> str:
    return f"/api/v1/courses/{course_id}/ai/questions"


def ask(actor: ActorFactory, course_id: str, question: str) -> Any:
    return actor.client.post(
        question_path(course_id),
        json={"question": question},
        headers=actor.headers(),
    )


def provider_response(content: dict[str, Any]) -> httpx.Response:
    return httpx.Response(
        200,
        json={"choices": [{"message": {"content": json.dumps(content, ensure_ascii=False)}}]},
        request=httpx.Request("POST", "https://ai.example.test/v1/chat/completions"),
    )


def response_context(response: httpx.Response):
    @contextmanager
    def opened():
        try:
            yield response
        finally:
            response.close()

    return opened()


def test_authentication_permission_and_published_visibility(
    application: FastAPI,
    actors: ActorFactory,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    employee = actors.login(EMPLOYEE)
    admin = actors.login(ADMIN)
    published = seed_published(db)
    draft = seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=seed_category(db),
        status="DRAFT",
    )
    monkeypatch.setattr(
        question_service,
        "generate_answer",
        lambda *_args: (_ for _ in ()).throw(AssertionError("must not call provider")),
    )

    with anonymous_client(application) as client:
        assert_error(
            client.post(question_path(published["courseId"]), json={"question": "问题"}),
            401,
            "UNAUTHENTICATED",
        )
    assert_error(ask(admin, published["courseId"], "问题"), 403, "FORBIDDEN")
    assert_error(ask(employee, str(uuid4()), "问题"), 404, "COURSE_NOT_FOUND")
    assert_error(ask(employee, draft["courseId"], "问题"), 404, "COURSE_NOT_FOUND")
    assert_error(
        employee.client.post(question_path(published["courseId"]), json={"question": "问题"}),
        403,
        "CSRF_TOKEN_MISSING",
    )
    assert table_count(db, "ai_question_logs") == 0


def test_sensitive_course_blocks_provider_storage_and_log(
    actors: ActorFactory,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    employee = actors.login(EMPLOYEE)
    sensitive = seed_published(db, sensitivity="SENSITIVE")
    monkeypatch.setattr(
        question_service,
        "generate_answer",
        lambda *_args: (_ for _ in ()).throw(AssertionError("must not call provider")),
    )
    monkeypatch.setattr(
        question_service,
        "_client",
        lambda _settings: (_ for _ in ()).throw(AssertionError("must not read storage")),
    )

    assert_error(ask(employee, sensitive["courseId"], "敏感问题"), 403, "AI_ASSISTANCE_DISABLED")
    assert table_count(db, "ai_question_logs") == 0


def test_question_length_boundaries_and_extra_course_id_rejected(
    actors: ActorFactory,
    db: Session,
    object_store: FakeObjectStore,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_published(db)
    object_store.add_transcript(seeded["courseId"], seeded["videoId"], ["核心概念"])
    monkeypatch.setattr(
        question_service,
        "generate_answer",
        lambda *_args: ai_provider.GeneratedAnswer(
            answer="回答", citations=[ai_provider.GeneratedCitation(0)]
        ),
    )

    data = assert_ok(ask(employee, seeded["courseId"], "问" * 4_000))
    assert data["disclaimer"] == "AI 生成内容仅供参考"
    for question in ("", "   ", "问" * 4_001):
        assert_error(ask(employee, seeded["courseId"], question), 400, "VALIDATION_ERROR")
    assert_error(
        employee.client.post(
            question_path(seeded["courseId"]),
            json={"question": "问题", "courseId": str(uuid4())},
            headers=employee.headers(),
        ),
        400,
        "VALIDATION_ERROR",
    )


def test_success_uses_only_current_course_and_returns_plain_text_citations(
    actors: ActorFactory,
    db: Session,
    settings: Settings,
    object_store: FakeObjectStore,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    employee = actors.login(EMPLOYEE)
    current = seed_published(db, title="当前课程")
    other = seed_published(db, title="其他课程", lecturer=LECTURER_B)
    object_store.add_transcript(
        current["courseId"],
        current["videoId"],
        [{"text": "核心概念是企业内部学习。", "startSec": 120}],
    )
    object_store.add_transcript(other["courseId"], other["videoId"], ["其他课程秘密内容"])
    seed_predefined(db, current, "预置问题", "预置回答")
    calls: list[dict[str, Any]] = []

    def post(_url: str, **kwargs: Any) -> httpx.Response:
        calls.append(kwargs)
        return provider_response(
            {
                "answer": "核心概念如下<script>alert(1)</script>",
                "citations": [
                    {
                        "sourceIndex": 0,
                        "chapterId": other["chapterId"],
                        "videoId": other["videoId"],
                        "startSec": 999,
                    }
                ],
            }
        )

    monkeypatch.setattr(
        ai_provider.httpx,
        "stream",
        lambda _method, _url, **kwargs: response_context(post(_url, **kwargs)),
    )
    response = ask(employee, current["courseId"], "请解释核心概念")
    data = assert_ok(response)
    assert data["answer"] == "核心概念如下<script>alert(1)</script>"
    assert data["citations"] == [
        {
            "chapterId": current["chapterId"],
            "videoId": current["videoId"],
            "title": "第一章",
            "startSec": 120,
        }
    ]
    assert data["degraded"] is False
    assert data["disclaimer"] == "AI 生成内容仅供参考"
    assert response.headers["cache-control"] == "no-store"
    assert len(calls) == 1
    request_payload = json.loads(calls[0]["json"]["messages"][1]["content"])
    assert request_payload["question"] == "请解释核心概念"
    assert "核心概念是企业内部学习" in request_payload["context"]
    assert "预置回答" in request_payload["context"]
    assert "当前课程摘要" in request_payload["context"]
    assert other["courseId"] not in json.dumps(request_payload, ensure_ascii=False)
    assert "其他课程秘密内容" not in json.dumps(request_payload, ensure_ascii=False)
    assert object_store.read_keys == [
        f"derived/{current['courseId']}/{current['videoId']}/transcript.json"
    ]

    reload(db)
    row = db.execute(
        text(
            "SELECT question, answer, citations_json, degraded, status FROM ai_question_logs"
            " WHERE id = :id"
        ),
        {"id": data["questionId"]},
    ).one()
    assert row[0] == "请解释核心概念" and row[3:] == (0, "SUCCESS")
    logged = json.dumps(row, ensure_ascii=False, default=str)
    assert settings.ai_api_key not in logged
    assert settings.ai_api_key not in caplog.text
    assert settings.ai_base_url not in caplog.text
    assert settings.ai_api_key not in response.text


def test_predefined_answer_degrades_when_ai_is_unavailable(
    actors: ActorFactory,
    db: Session,
    object_store: FakeObjectStore,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_published(db)
    question = "本课程的核心知识点是什么？"
    seed_predefined(db, seeded, question, "核心知识点是协作与复盘。")
    object_store.add_transcript(
        seeded["courseId"],
        seeded["videoId"],
        [{"text": question + "核心知识点是协作与复盘。", "startSec": 30}],
    )
    calls = 0

    def unavailable(*_args: Any) -> ai_provider.GeneratedAnswer:
        nonlocal calls
        calls += 1
        raise ai_provider.AIUnavailable("AI_DISABLED")

    monkeypatch.setattr(question_service, "generate_answer", unavailable)
    data = assert_ok(ask(employee, seeded["courseId"], question))
    assert calls == 1
    assert data["answer"] == "核心知识点是协作与复盘。"
    assert data["degraded"] is True
    assert data["citations"][0]["videoId"] == seeded["videoId"]
    assert data["citations"][0]["startSec"] == 30
    assert data["disclaimer"] == "AI 生成内容仅供参考"
    row = db.execute(
        text("SELECT degraded, status FROM ai_question_logs WHERE id = :id"),
        {"id": data["questionId"]},
    ).one()
    assert tuple(row) == (1, "SUCCESS")


def test_cross_course_predefined_source_cannot_be_used_for_degradation(
    actors: ActorFactory,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    employee = actors.login(EMPLOYEE)
    current = seed_published(db, title="当前课程")
    other = seed_published(db, title="其他课程", lecturer=LECTURER_B)
    payload = [
        {
            "id": str(uuid4()),
            "question": "核心问题",
            "answer": "跨课程答案",
            "source": {
                "chapterId": other["chapterId"],
                "videoId": other["videoId"],
                "title": "其他章节",
            },
        }
    ]
    db.execute(
        text(
            "INSERT INTO learning_assist_contents"
            " (course_id, status, summary, predefined_qa_json, source_version, generated_at)"
            " VALUES (:course_id, 'READY', '摘要', :questions, 1, UTC_TIMESTAMP(6))"
        ),
        {"course_id": current["courseId"], "questions": json.dumps(payload, ensure_ascii=False)},
    )
    db.commit()
    monkeypatch.setattr(
        question_service,
        "generate_answer",
        lambda *_args: (_ for _ in ()).throw(ai_provider.AIUnavailable("AI_DISABLED")),
    )

    assert_error(ask(employee, current["courseId"], "核心问题"), 503, "AI_SERVICE_UNAVAILABLE")
    assert table_count(db, "ai_question_logs") == 1


def test_ai_failure_returns_503_and_does_not_block_p0_learning(
    actors: ActorFactory,
    db: Session,
    settings: Settings,
    object_store: FakeObjectStore,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_published(db)
    seed_predefined(db, seeded, "不相关问题", "不相关回答")
    object_store.add_transcript(seeded["courseId"], seeded["videoId"], ["核心课程转写"])
    monkeypatch.setattr(
        question_service,
        "generate_answer",
        lambda *_args: (_ for _ in ()).throw(ai_provider.AIUnavailable("AI_DISABLED")),
    )

    assert_error(ask(employee, seeded["courseId"], "完全无关的问题"), 503, "AI_SERVICE_UNAVAILABLE")
    row = db.execute(text("SELECT answer, degraded, status FROM ai_question_logs")).one()
    assert tuple(row) == (None, 0, "FAILED")
    assert settings.ai_api_key not in caplog.text
    assert settings.ai_base_url not in caplog.text
    assert (
        assert_ok(employee.client.get(f"/api/v1/courses/{seeded['courseId']}/learning-assist"))[
            "summary"
        ]
        == "课程摘要"
    )
    assert (
        db.execute(
            text("SELECT status FROM videos WHERE id = :video_id"),
            {"video_id": seeded["videoId"]},
        ).scalar_one()
        == "READY"
    )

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
    stream = employee.client.get(
        f"/api/v1/courses/{seeded['courseId']}/videos/{seeded['videoId']}/stream",
        headers={"Range": "bytes=0-2"},
    )
    assert stream.status_code == 206 and stream.content == payload

    session_response = employee.client.post(
        f"/api/v1/courses/{seeded['courseId']}/learning-sessions",
        json={"sessionKey": str(uuid4()), "videoId": seeded["videoId"]},
        headers=employee.headers(),
    )
    session_id = assert_ok(session_response)["sessionId"]
    progress = employee.client.put(
        f"/api/v1/courses/{seeded['courseId']}/videos/{seeded['videoId']}/progress",
        json={
            "sessionId": session_id,
            "eventId": str(uuid4()),
            "sequence": 1,
            "positionSec": 10,
            "watchedDeltaSec": 10,
            "clientOccurredAt": utc_now().isoformat(),
        },
        headers=employee.headers(),
    )
    assert assert_ok(progress)["processingResult"] == "APPLIED"


def test_invalid_provider_citation_returns_503_without_cross_course_data(
    actors: ActorFactory,
    db: Session,
    object_store: FakeObjectStore,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_published(db)
    object_store.add_transcript(seeded["courseId"], seeded["videoId"], ["课程内容"])
    monkeypatch.setattr(
        question_service,
        "generate_answer",
        lambda *_args: ai_provider.GeneratedAnswer(
            answer="回答", citations=[ai_provider.GeneratedCitation(99)]
        ),
    )

    assert_error(ask(employee, seeded["courseId"], "课程内容"), 503, "AI_SERVICE_UNAVAILABLE")
    assert table_count(db, "ai_question_logs") == 1


def test_empty_provider_citations_are_rejected(
    actors: ActorFactory,
    db: Session,
    object_store: FakeObjectStore,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_published(db)
    object_store.add_transcript(seeded["courseId"], seeded["videoId"], ["课程内容"])
    monkeypatch.setattr(
        question_service,
        "generate_answer",
        lambda *_args: ai_provider.GeneratedAnswer(answer="回答", citations=[]),
    )

    assert_error(ask(employee, seeded["courseId"], "课程内容"), 503, "AI_SERVICE_UNAVAILABLE")
    assert table_count(db, "ai_question_logs") == 1


def test_rate_limit_is_scoped_by_user_and_course(
    actors: ActorFactory,
    db: Session,
    object_store: FakeObjectStore,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    employee = actors.login(EMPLOYEE)
    first = seed_published(db, title="限流课程一")
    second = seed_published(db, title="限流课程二")
    for seeded in (first, second):
        object_store.add_transcript(seeded["courseId"], seeded["videoId"], ["课程内容"])
    calls = 0

    def generated(*_args: Any) -> ai_provider.GeneratedAnswer:
        nonlocal calls
        calls += 1
        return ai_provider.GeneratedAnswer(
            answer="回答", citations=[ai_provider.GeneratedCitation(0)]
        )

    monkeypatch.setattr(question_service, "generate_answer", generated)
    for _ in range(question_service.RATE_LIMIT_REQUESTS):
        assert_ok(ask(employee, first["courseId"], "课程内容"))
    limited = ask(employee, first["courseId"], "课程内容")
    assert_error(limited, 429, "RATE_LIMITED")
    assert int(limited.headers["retry-after"]) >= 1
    assert calls == question_service.RATE_LIMIT_REQUESTS
    assert table_count(db, "ai_question_logs") == question_service.RATE_LIMIT_REQUESTS

    assert_ok(ask(employee, second["courseId"], "课程内容"))
    lecturer = actors.login(LECTURER_B)
    assert_ok(ask(lecturer, first["courseId"], "课程内容"))
    assert calls == question_service.RATE_LIMIT_REQUESTS + 2


def test_provider_retries_timeout_with_bounded_backoff(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = 0
    sleeps: list[int] = []

    def timeout(*_args: Any, **_kwargs: Any) -> httpx.Response:
        nonlocal calls
        calls += 1
        raise httpx.ReadTimeout("timeout")

    monkeypatch.setattr(ai_provider.httpx, "stream", timeout)
    monkeypatch.setattr(ai_provider.time, "sleep", sleeps.append)
    with pytest.raises(ai_provider.AIError):
        ai_provider.generate_answer(
            "问题",
            "课程内容",
            [{"chapterId": "ch", "videoId": "v", "title": "章节", "startSec": 0}],
            settings,
        )
    assert calls == ai_provider.MAX_ATTEMPTS == 3
    assert sleeps == [1, 2]


def test_provider_rejects_oversized_input_and_output(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sources = [{"chapterId": "ch", "videoId": "v", "title": "章节", "startSec": 0}]
    calls = 0

    def post(*_args: Any, **_kwargs: Any) -> httpx.Response:
        nonlocal calls
        calls += 1
        return provider_response(
            {"answer": "答" * (ai_provider.MAX_ANSWER_CHARS + 1), "citations": [{"sourceIndex": 0}]}
        )

    monkeypatch.setattr(
        ai_provider.httpx,
        "stream",
        lambda _method, _url, **kwargs: response_context(post(_url, **kwargs)),
    )
    with pytest.raises(ai_provider.AIError):
        ai_provider.generate_answer("问" * 4_001, "课程内容", sources, settings)
    with pytest.raises(ai_provider.AIError):
        ai_provider.generate_answer("问题", "课" * ai_provider.MAX_INPUT_CHARS, sources, settings)
    assert calls == 0
    with pytest.raises(ai_provider.AIError):
        ai_provider.generate_answer("问题", "课程内容", sources, settings)
    assert calls == 1


def test_sensitive_switch_during_generation_discards_answer_and_log(
    actors: ActorFactory,
    db: Session,
    engine: Engine,
    object_store: FakeObjectStore,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """D-045 M22：外呼窗口内课程切敏感时不得写日志，返回 403。"""
    from app.services.providers.ai import GeneratedAnswer, GeneratedCitation

    employee = actors.login(EMPLOYEE)
    seeded = seed_published(db, sensitivity="NORMAL")
    object_store.add_transcript(
        seeded["courseId"],
        seeded["videoId"],
        [{"text": "课程核心内容。", "startSec": 10}],
    )
    seed_predefined(db, seeded, "预置问题", "预置回答")

    def flip_and_answer(*_args: object, **_kwargs: object) -> GeneratedAnswer:
        with sessionmaker(bind=engine)() as other:
            # 与真实敏感切换流程一致：PUBLISHED 先下架（状态变更不得改版本/内容），
            # 清残留 AI 行后切敏感并递增版本（OFFLINE 分支要求 version+1）。
            other.execute(
                text("UPDATE courses SET status = 'OFFLINE' WHERE id = :course_id"),
                {"course_id": seeded["courseId"]},
            )
            other.execute(
                text("DELETE FROM learning_assist_contents WHERE course_id = :course_id"),
                {"course_id": seeded["courseId"]},
            )
            other.execute(
                text(
                    "UPDATE courses SET sensitivity = 'SENSITIVE', version = version + 1"
                    " WHERE id = :course_id"
                ),
                {"course_id": seeded["courseId"]},
            )
            other.commit()
        return GeneratedAnswer(answer="泄漏内容", citations=[GeneratedCitation(source_index=0)])

    monkeypatch.setattr(question_service, "generate_answer", flip_and_answer)

    assert_error(ask(employee, seeded["courseId"], "竞态问题"), 403, "AI_ASSISTANCE_DISABLED")
    assert table_count(db, "ai_question_logs") == 0
