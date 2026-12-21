"""课程学习辅助生成、状态写入与读取。"""

from __future__ import annotations

import json
import logging
import math
from typing import Any
from uuid import uuid4

import boto3
from botocore.client import ClientError
from botocore.config import Config
from sqlalchemy import text
from sqlalchemy.exc import InvalidRequestError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import utc_now
from app.models.media_job import MediaJob
from app.schemas.learning_assist import (
    LearningAssistData,
    LearningAssistQuestion,
    LearningAssistSource,
)
from app.services.course_catalog import iso_utc, require_learn_permission
from app.services.media_queue import (
    claimed_attempt,
    complete_job,
    fail_job,
    is_sensitive_job,
    lock_ai_job,
)
from app.services.providers.ai import generate_assistance
from app.services.session import AuthError, CurrentSession

logger = logging.getLogger(__name__)
DISCLAIMER = "AI 生成内容仅供参考"


class _TranscriptNotReady(RuntimeError):
    """ASR 尚未产出当前视频的转写对象。"""


def _finite_seconds(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    seconds = float(value)
    if not math.isfinite(seconds) or seconds < 0:
        return None
    return round(seconds, 3)


def _valid_time_range(
    start_value: object,
    end_value: object,
) -> tuple[float, float] | None:
    start = _finite_seconds(start_value)
    end = _finite_seconds(end_value)
    if start is None or end is None or end <= start:
        return None
    return start, end


def _transcript_segments(payload: object, source_index: int) -> list[dict[str, object]]:
    if not isinstance(payload, dict) or not isinstance(payload.get("segments"), list):
        raise RuntimeError("TRANSCRIPT_INVALID")
    segments: list[dict[str, object]] = []
    for item in payload["segments"]:
        if isinstance(item, str):
            text = item
            start_value: object = None
            end_value: object = None
        elif isinstance(item, dict):
            raw_text = item.get("text", item.get("content"))
            if not isinstance(raw_text, str):
                continue
            text = raw_text
            start_value = item.get("startSec")
            end_value = item.get("endSec")
        else:
            continue
        normalized = " ".join(text.split())
        if not normalized:
            continue
        segment: dict[str, object] = {"sourceIndex": source_index, "text": normalized}
        interval = _valid_time_range(start_value, end_value)
        if interval is not None:
            segment["startSec"], segment["endSec"] = interval
        segments.append(segment)
    return segments


def _client(settings: Settings) -> Any:
    return boto3.client(
        "s3",
        endpoint_url=settings.minio_internal_endpoint,
        aws_access_key_id=settings.minio_access_key,
        aws_secret_access_key=settings.minio_secret_key,
        region_name=settings.minio_region,
        config=Config(signature_version="s3v4"),
    )


def _sources(db: Session, course_id: str) -> list[dict[str, Any]]:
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
        {
            "chapterId": str(row[0]),
            "title": str(row[1]),
            "videoId": str(row[2]),
            "durationSec": float(row[3]) if row[3] is not None else None,
        }
        for row in rows
    ]


def _upsert_status(
    db: Session,
    course_id: str,
    *,
    status: str,
    source_version: int,
    summary: str | None = None,
    questions: list[dict[str, Any]] | None = None,
    failure_reason: str | None = None,
) -> None:
    now = utc_now()
    db.execute(
        text(
            "INSERT INTO learning_assist_contents"
            " (course_id, status, summary, predefined_qa_json, source_version, generated_at,"
            "  failure_reason, version, created_at, updated_at)"
            " VALUES (:course_id, :status, :summary, :questions, :source_version, :generated_at,"
            "         :failure_reason, 0, :now, :now)"
            " ON DUPLICATE KEY UPDATE"
            " status = IF(VALUES(source_version) >= source_version, VALUES(status), status),"
            " summary = IF(VALUES(source_version) >= source_version, VALUES(summary), summary),"
            " predefined_qa_json = IF(VALUES(source_version) >= source_version,"
            " VALUES(predefined_qa_json), predefined_qa_json),"
            " source_version = IF(VALUES(source_version) >= source_version,"
            " VALUES(source_version), source_version),"
            " generated_at = IF(VALUES(source_version) >= source_version,"
            " VALUES(generated_at), generated_at),"
            " failure_reason = IF(VALUES(source_version) >= source_version,"
            " VALUES(failure_reason), failure_reason),"
            " version = IF(VALUES(source_version) >= source_version, version + 1, version),"
            " updated_at = IF(VALUES(source_version) >= source_version, :now, updated_at)"
        ),
        {
            "course_id": course_id,
            "status": status,
            "summary": summary,
            "questions": (
                None
                if questions is None
                else json.dumps(questions, ensure_ascii=False, separators=(",", ":"))
            ),
            "source_version": source_version,
            "generated_at": now if status == "READY" else None,
            "failure_reason": failure_reason,
            "now": now,
        },
    )


def process_assistance_job(db: Session, settings: Settings, job: MediaJob) -> None:
    try:
        db.refresh(job)
        attempt = claimed_attempt(job)
        if job.status != "RUNNING" or job.course_id is None or int(job.attempt_count) != attempt:
            return
    except InvalidRequestError:
        db.rollback()
        return
    if is_sensitive_job(db, job):
        fail_job(
            db,
            job.id,
            "SENSITIVE_AI_FORBIDDEN",
            permanent=True,
            attempt_count=attempt,
        )
        return

    running, sensitive = lock_ai_job(db, job)
    if not running:
        return
    if sensitive:
        fail_job(
            db,
            job.id,
            "SENSITIVE_AI_FORBIDDEN",
            permanent=True,
            attempt_count=attempt,
        )
        return
    course = db.execute(
        text("SELECT version FROM courses WHERE id = :course_id"),
        {"course_id": job.course_id},
    ).scalar_one_or_none()
    if course is None:
        fail_job(db, job.id, "COURSE_NOT_FOUND", permanent=True, attempt_count=attempt)
        return
    source_version = int(course)
    if int(job.content_version) != source_version:
        fail_job(
            db,
            job.id,
            "STALE_SOURCE_VERSION",
            permanent=True,
            attempt_count=attempt,
        )
        return
    sources = _sources(db, job.course_id)
    if not sources:
        _upsert_status(db, job.course_id, status="EMPTY", source_version=source_version)
        complete_job(db, job.id, attempt_count=attempt)
        return

    _upsert_status(db, job.course_id, status="PROCESSING", source_version=source_version)
    try:
        client = _client(settings)
        transcripts: list[dict[str, object]] = []
        for source_index, source in enumerate(sources):
            key = f"derived/{job.course_id}/{source['videoId']}/transcript.json"
            try:
                response = client.get_object(Bucket=settings.minio_bucket, Key=key)
            except ClientError as exc:
                error = exc.response.get("Error", {})
                if error.get("Code") in {"NoSuchKey", "NotFound", "404"}:
                    raise _TranscriptNotReady("TRANSCRIPT_UNAVAILABLE") from exc
                raise
            payload = json.loads(response["Body"].read())
            transcripts.extend(_transcript_segments(payload, source_index))
        if not transcripts:
            raise RuntimeError("TRANSCRIPT_EMPTY")
        # 课程行锁覆盖 provider 外发、数据库状态与 MinIO derived 写入。
        generated = generate_assistance(transcripts, sources, settings)
        questions: list[dict[str, Any]] = []
        for item in generated.questions:
            if item.source_index >= len(sources):
                raise RuntimeError("AI_SOURCE_INVALID")
            source = sources[item.source_index]
            source_payload: dict[str, Any] = {
                "chapterId": source["chapterId"],
                "videoId": source["videoId"],
                "title": source["title"],
            }
            interval = _valid_time_range(item.start_sec, item.end_sec)
            duration = source.get("durationSec")
            if interval is not None and duration is not None and interval[1] > float(duration):
                interval = None
            if interval is not None:
                source_payload["startSec"], source_payload["endSec"] = interval
            questions.append(
                {
                    "id": str(uuid4()),
                    "question": item.question,
                    "answer": item.answer,
                    "source": source_payload,
                }
            )
        _upsert_status(
            db,
            job.course_id,
            status="READY",
            source_version=source_version,
            summary=generated.summary,
            questions=questions,
        )
        client.put_object(
            Bucket=settings.minio_bucket,
            Key=f"derived/{job.course_id}/summary.json",
            Body=json.dumps(
                {"summary": generated.summary, "questions": questions, "disclaimer": DISCLAIMER},
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode("utf-8"),
            ContentType="application/json",
        )
        complete_job(db, job.id, attempt_count=attempt)
    except Exception as exc:
        db.rollback()
        if not isinstance(exc, _TranscriptNotReady):
            logger.exception(
                "learning_assist_failed", extra={"courseId": job.course_id, "jobId": job.id}
            )
        # rollback 释放了课程锁；写失败状态前必须重新当前读并确认敏感性/任务状态。
        running, sensitive = lock_ai_job(db, job)
        if not running or sensitive:
            db.rollback()
            return
        current_version = db.execute(
            text("SELECT version FROM courses WHERE id = :course_id"),
            {"course_id": job.course_id},
        ).scalar_one_or_none()
        if current_version is None or int(current_version) != source_version:
            db.rollback()
            return
        transcript_pending = isinstance(exc, _TranscriptNotReady)
        _upsert_status(
            db,
            job.course_id,
            status="PENDING" if transcript_pending else "FAILED",
            source_version=source_version,
            failure_reason=None if transcript_pending else type(exc).__name__,
        )
        fail_job(db, job.id, type(exc).__name__, attempt_count=attempt)


def get_learning_assist(db: Session, current: CurrentSession, course_id: str) -> LearningAssistData:
    require_learn_permission(current)
    course = (
        db.execute(
            text("SELECT status, sensitivity, version FROM courses WHERE id = :course_id"),
            {"course_id": course_id},
        )
        .mappings()
        .first()
    )
    if course is None or str(course["status"]) != "PUBLISHED":
        raise AuthError(404, "COURSE_NOT_FOUND", "Course not found")
    if str(course["sensitivity"]) == "SENSITIVE":
        return LearningAssistData(courseId=course_id, status="DISABLED")
    sources = _sources(db, course_id)
    if not sources:
        return LearningAssistData(courseId=course_id, status="EMPTY")
    row = (
        db.execute(
            text(
                "SELECT status, summary, predefined_qa_json, generated_at, source_version"
                " FROM learning_assist_contents WHERE course_id = :course_id"
            ),
            {"course_id": course_id},
        )
        .mappings()
        .first()
    )
    if row is None or int(row["source_version"]) != int(course["version"]):
        return LearningAssistData(courseId=course_id, status="PENDING")
    status = str(row["status"])
    if status != "READY":
        return LearningAssistData(courseId=course_id, status=status)
    raw_questions = json.loads(str(row["predefined_qa_json"] or "[]"))
    valid_sources = {(str(source["chapterId"]), str(source["videoId"])) for source in sources}
    source_durations = {
        (str(source["chapterId"]), str(source["videoId"])): source.get("durationSec")
        for source in sources
    }
    questions: list[LearningAssistQuestion] = []
    for item in raw_questions:
        if not isinstance(item, dict) or not isinstance(item.get("source"), dict):
            continue
        raw_source = item["source"]
        source_key = (str(raw_source.get("chapterId", "")), str(raw_source.get("videoId", "")))
        if source_key not in valid_sources:
            continue
        interval = _valid_time_range(raw_source.get("startSec"), raw_source.get("endSec"))
        duration = source_durations.get(source_key)
        if interval is not None and duration is not None and interval[1] > float(duration):
            interval = None
        source_payload: dict[str, Any] = {
            "chapterId": source_key[0],
            "videoId": source_key[1],
        }
        if interval is not None:
            source_payload["startSec"], source_payload["endSec"] = interval
        fields = (
            item.get("id"),
            item.get("question"),
            item.get("answer"),
            raw_source.get("title"),
        )
        if not all(isinstance(value, str) and value for value in fields):
            # 持久化 JSON 缺字段时跳过该条，避免读取接口因单条脏数据整体 500。
            continue
        question_id, question_text, answer_text, source_title = (str(value) for value in fields)
        source_payload["title"] = source_title
        questions.append(
            LearningAssistQuestion(
                id=question_id,
                question=question_text,
                answer=answer_text,
                source=LearningAssistSource(**source_payload),
            )
        )
    return LearningAssistData(
        courseId=course_id,
        status="READY",
        summary=str(row["summary"] or ""),
        questions=questions,
        disclaimer=DISCLAIMER,
        generatedAt=iso_utc(row["generated_at"]),
    )
