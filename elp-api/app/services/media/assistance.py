"""课程学习辅助生成、状态写入与读取。"""

from __future__ import annotations

import json
import logging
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
from app.services.media_queue import complete_job, fail_job, is_sensitive_job, lock_ai_job
from app.services.providers.ai import generate_assistance
from app.services.session import AuthError, CurrentSession

logger = logging.getLogger(__name__)
DISCLAIMER = "AI 生成内容仅供参考"


class _TranscriptNotReady(RuntimeError):
    """ASR 尚未产出当前视频的转写对象。"""


def _client(settings: Settings) -> Any:
    return boto3.client(
        "s3",
        endpoint_url=settings.minio_internal_endpoint,
        aws_access_key_id=settings.minio_access_key,
        aws_secret_access_key=settings.minio_secret_key,
        region_name=settings.minio_region,
        config=Config(signature_version="s3v4"),
    )


def _sources(db: Session, course_id: str) -> list[dict[str, str]]:
    rows = db.execute(
        text(
            "SELECT ch.id, ch.title, v.id FROM course_chapters ch"
            " JOIN videos v ON v.chapter_id = ch.id"
            " WHERE ch.course_id = :course_id AND ch.enabled = 1 AND v.enabled = 1"
            "   AND v.status = 'READY' ORDER BY ch.sort_order, v.sort_order, v.id"
        ),
        {"course_id": course_id},
    ).all()
    return [
        {"chapterId": str(row[0]), "title": str(row[1]), "videoId": str(row[2])} for row in rows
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
            " ON DUPLICATE KEY UPDATE status = VALUES(status), summary = VALUES(summary),"
            " predefined_qa_json = VALUES(predefined_qa_json),"
            " source_version = VALUES(source_version), generated_at = VALUES(generated_at),"
            " failure_reason = VALUES(failure_reason), version = version + 1, updated_at = :now"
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
        if job.status != "RUNNING" or job.course_id is None:
            return
    except InvalidRequestError:
        db.rollback()
        return
    if is_sensitive_job(db, job):
        fail_job(db, job.id, "SENSITIVE_AI_FORBIDDEN", permanent=True)
        return

    running, sensitive = lock_ai_job(db, job)
    if not running:
        return
    if sensitive:
        fail_job(db, job.id, "SENSITIVE_AI_FORBIDDEN", permanent=True)
        return
    course = db.execute(
        text("SELECT version FROM courses WHERE id = :course_id"),
        {"course_id": job.course_id},
    ).scalar_one_or_none()
    if course is None:
        fail_job(db, job.id, "COURSE_NOT_FOUND", permanent=True)
        return
    source_version = int(course)
    sources = _sources(db, job.course_id)
    if not sources:
        _upsert_status(db, job.course_id, status="EMPTY", source_version=source_version)
        complete_job(db, job.id)
        return

    _upsert_status(db, job.course_id, status="PROCESSING", source_version=source_version)
    try:
        client = _client(settings)
        transcripts: list[str] = []
        for source in sources:
            key = f"derived/{job.course_id}/{source['videoId']}/transcript.json"
            try:
                response = client.get_object(Bucket=settings.minio_bucket, Key=key)
            except ClientError as exc:
                error = exc.response.get("Error", {})
                if error.get("Code") in {"NoSuchKey", "NotFound", "404"}:
                    raise _TranscriptNotReady("TRANSCRIPT_UNAVAILABLE") from exc
                raise
            payload = json.loads(response["Body"].read())
            segments = payload.get("segments")
            if not isinstance(segments, list):
                raise RuntimeError("TRANSCRIPT_INVALID")
            transcripts.extend(str(item) for item in segments if isinstance(item, str))
        transcript = "\n".join(transcripts)
        if not transcript.strip():
            raise RuntimeError("TRANSCRIPT_EMPTY")
        # 课程行锁覆盖 provider 外发、数据库状态与 MinIO derived 写入。
        generated = generate_assistance(transcript, sources, settings)
        questions: list[dict[str, Any]] = []
        for item in generated.questions:
            if item.source_index >= len(sources):
                raise RuntimeError("AI_SOURCE_INVALID")
            source = sources[item.source_index]
            questions.append(
                {
                    "id": str(uuid4()),
                    "question": item.question,
                    "answer": item.answer,
                    "source": {
                        "chapterId": source["chapterId"],
                        "videoId": source["videoId"],
                        "title": source["title"],
                    },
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
        complete_job(db, job.id)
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
        if current_version is None:
            db.rollback()
            return
        transcript_pending = isinstance(exc, _TranscriptNotReady)
        _upsert_status(
            db,
            job.course_id,
            status="PENDING" if transcript_pending else "FAILED",
            source_version=int(current_version),
            failure_reason=None if transcript_pending else type(exc).__name__,
        )
        fail_job(db, job.id, type(exc).__name__)


def get_learning_assist(db: Session, current: CurrentSession, course_id: str) -> LearningAssistData:
    require_learn_permission(current)
    course = (
        db.execute(
            text("SELECT status, sensitivity FROM courses WHERE id = :course_id"),
            {"course_id": course_id},
        )
        .mappings()
        .first()
    )
    if course is None or str(course["status"]) != "PUBLISHED":
        raise AuthError(404, "COURSE_NOT_FOUND", "Course not found")
    if str(course["sensitivity"]) == "SENSITIVE":
        return LearningAssistData(courseId=course_id, status="DISABLED")
    if not _sources(db, course_id):
        return LearningAssistData(courseId=course_id, status="EMPTY")
    row = (
        db.execute(
            text(
                "SELECT status, summary, predefined_qa_json, generated_at"
                " FROM learning_assist_contents WHERE course_id = :course_id"
            ),
            {"course_id": course_id},
        )
        .mappings()
        .first()
    )
    if row is None:
        return LearningAssistData(courseId=course_id, status="PENDING")
    status = str(row["status"])
    if status != "READY":
        return LearningAssistData(courseId=course_id, status=status)
    raw_questions = json.loads(str(row["predefined_qa_json"] or "[]"))
    questions = [
        LearningAssistQuestion(
            id=str(item["id"]),
            question=str(item["question"]),
            answer=str(item["answer"]),
            source=LearningAssistSource(
                chapterId=str(item["source"]["chapterId"]),
                videoId=str(item["source"]["videoId"]),
                title=str(item["source"]["title"]),
            ),
        )
        for item in raw_questions
    ]
    return LearningAssistData(
        courseId=course_id,
        status="READY",
        summary=str(row["summary"]),
        questions=questions,
        disclaimer=DISCLAIMER,
        generatedAt=iso_utc(row["generated_at"]),
    )
