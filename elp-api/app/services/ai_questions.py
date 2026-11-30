"""P1 当前课程检索、实时 AI 问答、预置降级与脱敏日志。"""

from __future__ import annotations

import json
import logging
import math
import re
import time
from collections import deque
from dataclasses import dataclass
from threading import Lock
from typing import Any, cast
from uuid import uuid4

import boto3
from botocore.client import ClientError
from botocore.config import Config
from botocore.exceptions import BotoCoreError
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.schemas.ai_question import AICitation, AIQuestionData, AIQuestionRequest
from app.services.course_access import extract_signal_code
from app.services.course_catalog import require_learn_permission
from app.services.providers.ai import (
    MAX_ANSWER_CHARS,
    AIError,
    AIUnavailable,
    GeneratedAnswer,
    generate_answer,
)
from app.services.session import AuthError, CurrentSession

logger = logging.getLogger(__name__)
DISCLAIMER = "AI 生成内容仅供参考"
RATE_LIMIT_REQUESTS = 10
RATE_LIMIT_WINDOW_SECONDS = 60
MAX_CONTEXT_CHARS = 60_000
MAX_CONTEXT_CHUNKS = 12
MAX_CHUNK_CHARS = 6_000
MAX_SUMMARY_CHARS = 20_000
MAX_TRANSCRIPT_BYTES = 256_000
MAX_TRANSCRIPT_CHUNKS = 1_000
FALLBACK_MATCH_THRESHOLD = 0.60


class AIQuestionRateLimiter:
    """Process-local per-user/per-course limiter for the single API worker baseline."""

    def __init__(
            self,
            max_requests: int = RATE_LIMIT_REQUESTS,
            window_seconds: int = RATE_LIMIT_WINDOW_SECONDS,
    ) -> None:
        self._max_requests = max_requests
        self._window_seconds = window_seconds
        self._requests: dict[str, deque[float]] = {}
        self._lock = Lock()

    def check(self, user_id: str, course_id: str) -> int | None:
        checked_at = time.monotonic()
        key = f"{user_id}:{course_id}"
        with self._lock:
            requests = self._requests.setdefault(key, deque())
            cutoff = checked_at - self._window_seconds
            while requests and requests[0] <= cutoff:
                requests.popleft()
            if len(requests) >= self._max_requests:
                return max(1, math.ceil(requests[0] + self._window_seconds - checked_at))
            requests.append(checked_at)
            self._purge(cutoff)
        return None

    def clear(self) -> None:
        with self._lock:
            self._requests.clear()

    def _purge(self, cutoff: float) -> None:
        expired = [
            key
            for key, requests in self._requests.items()
            if not requests or requests[-1] <= cutoff
        ]
        for key in expired:
            del self._requests[key]


ai_question_rate_limiter = AIQuestionRateLimiter()


@dataclass(frozen=True)
class _Source:
    chapter_id: str
    video_id: str
    title: str
    duration_sec: int


@dataclass(frozen=True)
class _Chunk:
    source: _Source
    text: str
    kind: str
    order: int
    start_sec: int


@dataclass(frozen=True)
class _PredefinedAnswer:
    question: str
    answer: str
    source: _Source


@dataclass(frozen=True)
class _Retrieval:
    chunks: list[_Chunk]
    predefined: list[_PredefinedAnswer]
    summary: str


def _client(settings: Settings) -> Any:
    return boto3.client(
        "s3",
        endpoint_url=settings.minio_internal_endpoint,
        aws_access_key_id=settings.minio_access_key,
        aws_secret_access_key=settings.minio_secret_key,
        region_name=settings.minio_region,
        config=Config(
            signature_version="s3v4",
            connect_timeout=3,
            read_timeout=5,
            retries={"max_attempts": 1},
        ),
    )


def _visible_normal_course(db: Session, course_id: str) -> dict[str, Any]:
    row = (
        db.execute(
            text(
                "SELECT status, sensitivity, title, summary FROM courses"
                " WHERE id = :course_id FOR UPDATE"
            ),
            {"course_id": course_id},
        )
        .mappings()
        .first()
    )
    if row is None or str(row["status"]) != "PUBLISHED":
        raise AuthError(404, "COURSE_NOT_FOUND", "Course not found")
    if str(row["sensitivity"]) == "SENSITIVE":
        raise AuthError(403, "AI_ASSISTANCE_DISABLED", "AI assistance is disabled")
    return dict(row)


def _ensure_writable_course(db: Session, course_id: str) -> None:
    """写 AI 日志前重验课程仍为 PUBLISHED+NORMAL。

    阶段二外呼期间课程可能被切换为 SENSITIVE 或下架；写日志前用当前事务快照
    重验，未通过的敏感课程不得留下任何 AI 日志（DB 触发器兜底并发窗口）。
    """
    row = (
        db.execute(
            text("SELECT status, sensitivity FROM courses WHERE id = :course_id"),
            {"course_id": course_id},
        )
        .mappings()
        .first()
    )
    if row is None:
        raise AuthError(404, "COURSE_NOT_FOUND", "Course not found")
    if str(row["sensitivity"]) == "SENSITIVE":
        # 先判敏感再判下架：敏感切换伴随下架时仍返回 403 契约码。
        raise AuthError(403, "AI_ASSISTANCE_DISABLED", "AI assistance is disabled")
    if str(row["status"]) != "PUBLISHED":
        raise AuthError(404, "COURSE_NOT_FOUND", "Course not found")


def _write_log_guarded(
        db: Session,
        current: CurrentSession,
        course_id: str,
        question_id: str,
        question: str,
        *,
        answer: str | None,
        citations: list[AICitation],
        degraded: bool,
) -> None:
    """写入 AI 日志；并发敏感切换以 403 收敛，绝不留下敏感课程的 AI 日志。

    触发器以 SIGNAL(1644) 拒绝；触发器读取课程行与外呼事务快照冲突时驱动也可能
    报 1020（Record has changed）——此时回滚后重验课程状态再重试一次。
    """
    for attempt in (0, 1):
        try:
            _write_log(
                db,
                current,
                course_id,
                question_id,
                question,
                answer=answer,
                citations=citations,
                degraded=degraded,
            )
            return
        except DBAPIError as exc:
            db.rollback()
            if extract_signal_code(exc) == "SENSITIVE_AI_FORBIDDEN":
                # 触发器兜底命中：外呼窗口内课程已切敏感，不留下任何 AI 日志。
                raise AuthError(
                    403, "AI_ASSISTANCE_DISABLED", "AI assistance is disabled"
                ) from exc
            if attempt == 0:
                # 并发窗口冲突：重验课程状态（已切敏感/下架则抛 403/404），再试一次。
                _ensure_writable_course(db, course_id)
                continue
            raise


def _sources(db: Session, course_id: str) -> list[_Source]:
    rows = db.execute(
        text(
            "SELECT ch.id, ch.title, v.id, v.duration_sec FROM course_chapters ch"
            " JOIN videos v ON v.chapter_id = ch.id"
            " WHERE ch.course_id = :course_id AND ch.enabled = 1 AND v.enabled = 1"
            "   AND v.status = 'READY' ORDER BY ch.sort_order, v.sort_order, v.id"
        ),
        {"course_id": course_id},
    ).all()
    return [
        _Source(
            chapter_id=str(row[0]),
            title=str(row[1]),
            video_id=str(row[2]),
            duration_sec=int(row[3] or 0),
        )
        for row in rows
    ]


def _transcript_chunks(
        client: Any,
        settings: Settings,
        course_id: str,
        source: _Source,
        first_order: int,
) -> list[_Chunk]:
    key = f"derived/{course_id}/{source.video_id}/transcript.json"
    response = client.get_object(Bucket=settings.minio_bucket, Key=key)
    body = response.get("Body")
    if body is None:
        return []
    try:
        raw = body.read(MAX_TRANSCRIPT_BYTES + 1)
    finally:
        body.close()
    if len(raw) > MAX_TRANSCRIPT_BYTES:
        return []
    payload = json.loads(raw)
    if not isinstance(payload, dict):
        return []
    if payload.get("courseId", course_id) != course_id:
        return []
    if payload.get("videoId", source.video_id) != source.video_id:
        return []
    segments = payload.get("segments")
    if not isinstance(segments, list):
        return []
    chunks: list[_Chunk] = []
    for segment in segments[:MAX_TRANSCRIPT_CHUNKS]:
        start_sec = 0
        if isinstance(segment, str):
            value = segment
        elif isinstance(segment, dict):
            raw_value = segment.get("text", segment.get("content"))
            if not isinstance(raw_value, str):
                continue
            value = raw_value
            raw_start = segment.get("startSec", 0)
            if isinstance(raw_start, (int, float)) and not isinstance(raw_start, bool):
                start_sec = max(0, min(int(raw_start), source.duration_sec))
        else:
            continue
        normalized = re.sub(r"\s+", " ", value).strip()
        if not normalized:
            continue
        chunks.append(
            _Chunk(
                source=source,
                text=normalized[:MAX_CHUNK_CHARS],
                kind="视频转写",
                order=first_order + len(chunks),
                start_sec=start_sec,
            )
        )
    return chunks


def _predefined_answers(
        db: Session, course_id: str, sources: list[_Source]
) -> list[_PredefinedAnswer]:
    by_video = {source.video_id: source for source in sources}
    row = (
        db.execute(
            text(
                "SELECT status, predefined_qa_json FROM learning_assist_contents"
                " WHERE course_id = :course_id"
            ),
            {"course_id": course_id},
        )
        .mappings()
        .first()
    )
    if row is None or str(row["status"]) != "READY":
        return []
    raw = row["predefined_qa_json"]
    try:
        items = json.loads(raw) if isinstance(raw, str) else raw
    except (TypeError, ValueError):
        return []
    if not isinstance(items, list):
        return []
    answers: list[_PredefinedAnswer] = []
    for item in items[:200]:
        if not isinstance(item, dict):
            continue
        question = item.get("question")
        answer = item.get("answer")
        raw_source = item.get("source")
        if (
                not isinstance(question, str)
                or not question.strip()
                or len(question.strip()) > 4_000
                or not isinstance(answer, str)
                or not answer.strip()
                or len(answer.strip()) > MAX_ANSWER_CHARS
                or not isinstance(raw_source, dict)
        ):
            continue
        source = by_video.get(str(raw_source.get("videoId", "")))
        if source is None or str(raw_source.get("chapterId", "")) != source.chapter_id:
            continue
        answers.append(
            _PredefinedAnswer(question=question.strip(), answer=answer.strip(), source=source)
        )
    return answers


def _retrieve(
        db: Session, settings: Settings, course: dict[str, Any], course_id: str
) -> _Retrieval:
    sources = _sources(db, course_id)
    chunks: list[_Chunk] = []
    if sources:
        try:
            client = _client(settings)
        except (BotoCoreError, ValueError):
            client = None
        if client is not None:
            for source in sources:
                try:
                    chunks.extend(
                        _transcript_chunks(client, settings, course_id, source, len(chunks))
                    )
                except (BotoCoreError, ClientError, OSError, TypeError, ValueError, KeyError):
                    continue
                if len(chunks) >= MAX_TRANSCRIPT_CHUNKS:
                    break
    summary = str(course.get("summary") or "")[:MAX_SUMMARY_CHARS]
    predefined = _predefined_answers(db, course_id, sources)
    first_predefined_order = len(chunks)
    chunks.extend(
        _Chunk(
            source=item.source,
            text=f"问题：{item.question}\n回答：{item.answer}",
            kind="预置问答",
            order=first_predefined_order + index,
            start_sec=0,
        )
        for index, item in enumerate(predefined)
    )
    return _Retrieval(
        chunks=chunks[:MAX_TRANSCRIPT_CHUNKS],
        predefined=predefined,
        summary=summary,
    )


def _terms(value: str) -> set[str]:
    normalized = value.casefold()
    terms = set(re.findall(r"[a-z0-9_]+", normalized))
    for run in re.findall(r"[\u3400-\u9fff]+", normalized):
        if len(run) == 1:
            terms.add(run)
        else:
            terms.update(run[index: index + 2] for index in range(len(run) - 1))
    return terms


def _relevance(question: str, value: str) -> float:
    normalized_question = re.sub(r"[\W_]+", "", question.casefold())
    normalized_value = re.sub(r"[\W_]+", "", value.casefold())
    if not normalized_question:
        return 0.0
    if normalized_question == normalized_value:
        return 1.0
    if len(normalized_question) >= 2 and normalized_question in normalized_value:
        return 0.90
    question_terms = _terms(question)
    if not question_terms:
        return 0.0
    overlap = len(question_terms & _terms(value)) / len(question_terms)
    question_han = set(re.findall(r"[\u3400-\u9fff]", question.casefold()))
    if len(question_han) < 2:
        return overlap
    value_han = set(re.findall(r"[\u3400-\u9fff]", value.casefold()))
    character_overlap = len(question_han & value_han) / len(question_han)
    return max(overlap, character_overlap)


def _prompt(retrieval: _Retrieval, question: str) -> tuple[str, list[dict[str, object]]]:
    ranked = sorted(
        retrieval.chunks,
        key=lambda chunk: (-_relevance(question, chunk.text), chunk.order),
    )
    selected: list[_Chunk] = []
    used_chars = 0
    for chunk in ranked:
        if len(selected) >= MAX_CONTEXT_CHUNKS:
            break
        if used_chars + len(chunk.text) > MAX_CONTEXT_CHARS:
            continue
        selected.append(chunk)
        used_chars += len(chunk.text)
    parts: list[str] = []
    remaining = MAX_CONTEXT_CHARS
    if retrieval.summary:
        summary = retrieval.summary[:remaining]
        parts.append(f"课程摘要（背景资料）：{summary}")
        remaining -= len(summary)
    sources: list[dict[str, object]] = []
    for index, chunk in enumerate(selected):
        source = chunk.source
        entry = (
            f"[{index}] {chunk.kind}；章节：{source.title}；视频：{source.video_id}；"
            f"startSec：{chunk.start_sec}\n{chunk.text}"
        )
        if len(entry) > remaining:
            entry = entry[:remaining]
        if not entry:
            break
        parts.append(entry)
        remaining -= len(entry)
        sources.append(
            {
                "chapterId": source.chapter_id,
                "videoId": source.video_id,
                "title": source.title,
                "startSec": chunk.start_sec,
            }
        )
    return "\n\n".join(parts), sources


def _citations(generated: GeneratedAnswer, sources: list[dict[str, object]]) -> list[AICitation]:
    if not generated.citations:
        raise AIError("AI_SOURCE_INVALID")
    citations: list[AICitation] = []
    seen: set[tuple[str, str, int]] = set()
    for item in generated.citations:
        if item.source_index >= len(sources):
            raise AIError("AI_SOURCE_INVALID")
        source = sources[item.source_index]
        citation = AICitation(
            chapterId=str(source["chapterId"]),
            videoId=str(source["videoId"]),
            title=str(source["title"]),
            startSec=cast(int, source["startSec"]),
        )
        key = (citation.chapterId, citation.videoId, citation.startSec)
        if key not in seen:
            citations.append(citation)
            seen.add(key)
    return citations


def _fallback(retrieval: _Retrieval, question: str) -> tuple[str, AICitation] | None:
    candidates = sorted(
        retrieval.predefined,
        key=lambda item: -_relevance(question, f"{item.question}\n{item.answer}"),
    )
    if not candidates:
        return None
    best = candidates[0]
    if _relevance(question, f"{best.question}\n{best.answer}") < FALLBACK_MATCH_THRESHOLD:
        return None
    start_sec = 0
    same_video = [
        chunk for chunk in retrieval.chunks if chunk.source.video_id == best.source.video_id
    ]
    if same_video:
        closest = max(same_video, key=lambda chunk: _relevance(question, chunk.text))
        if _relevance(question, closest.text) > 0:
            start_sec = closest.start_sec
    return best.answer, AICitation(
        chapterId=best.source.chapter_id,
        videoId=best.source.video_id,
        title=best.source.title,
        startSec=start_sec,
    )


def _write_log(
        db: Session,
        current: CurrentSession,
        course_id: str,
        question_id: str,
        question: str,
        *,
        answer: str | None,
        citations: list[AICitation],
        degraded: bool,
) -> None:
    db.execute(
        text(
            "INSERT INTO ai_question_logs"
            " (id, user_id, course_id, question, answer, citations_json, degraded, status)"
            " VALUES (:id, :user_id, :course_id, :question, :answer, :citations,"
            "         :degraded, :status)"
        ),
        {
            "id": question_id,
            "user_id": current.user.id,
            "course_id": course_id,
            "question": question,
            "answer": answer,
            "citations": (
                json.dumps(
                    [citation.model_dump(mode="json") for citation in citations],
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
                if answer is not None
                else None
            ),
            "degraded": int(degraded),
            "status": "SUCCESS" if answer is not None else "FAILED",
        },
    )
    db.commit()


def answer_question(
        db: Session,
        current: CurrentSession,
        course_id: str,
        payload: AIQuestionRequest,
        settings: Settings,
        *,
        request_id: str,
) -> AIQuestionData:
    require_learn_permission(current)
    course = _visible_normal_course(db, course_id)
    retry_after = ai_question_rate_limiter.check(current.user.id, course_id)
    if retry_after is not None:
        raise AuthError(
            429,
            "RATE_LIMITED",
            "Too many AI questions for this course",
            headers={"Retry-After": str(retry_after)},
        )
    # 阶段一提交：释放课程行锁后再做检索与外部 AI 调用，避免同课程问答与
    # 课程管理写操作在整段外呼期间互相阻塞（敏感竞态由阶段三重验 + 触发器兜底）。
    db.commit()

    question_id = str(uuid4())
    retrieval = _retrieve(db, settings, course, course_id)
    degraded = False
    try:
        context, sources = _prompt(retrieval, payload.question)
        if not sources:
            raise AIUnavailable("CONTEXT_UNAVAILABLE")
        generated = generate_answer(payload.question, context, sources, settings)
        answer = generated.answer
        citations = _citations(generated, sources)
    except AIError as exc:
        fallback = _fallback(retrieval, payload.question)
        if fallback is None:
            _ensure_writable_course(db, course_id)
            _write_log_guarded(
                db,
                current,
                course_id,
                question_id,
                payload.question,
                answer=None,
                citations=[],
                degraded=False,
            )
            logger.warning(
                "ai_question_unavailable",
                extra={
                    "userId": current.user.id,
                    "courseId": course_id,
                    "questionId": question_id,
                    "requestId": request_id,
                    "errorType": type(exc).__name__,
                },
            )
            raise AuthError(
                503, "AI_SERVICE_UNAVAILABLE", "AI service is unavailable"
            ) from exc
        answer, citation = fallback
        citations = [citation]
        degraded = True

    _ensure_writable_course(db, course_id)
    _write_log_guarded(
        db,
        current,
        course_id,
        question_id,
        payload.question,
        answer=answer,
        citations=citations,
        degraded=degraded,
    )
    return AIQuestionData(
        questionId=question_id,
        answer=answer,
        citations=citations,
        degraded=degraded,
        disclaimer=DISCLAIMER,
    )
