"""视频转音频、ASR、转写清洗分段与派生对象写入。"""

from __future__ import annotations

import json
import logging
import re
import tempfile
from pathlib import Path
from typing import Any

import boto3
from botocore.config import Config
from sqlalchemy import text
from sqlalchemy.exc import InvalidRequestError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.media_job import MediaJob
from app.services.media.audio import extract_audio
from app.services.media.ffmpeg import download_object
from app.services.media_queue import complete_job, fail_job, is_sensitive_job, lock_ai_job
from app.services.providers.asr import (
    ASRError,
    TranscriptSegment,
    transcribe_audio_segments,
)

logger = logging.getLogger(__name__)

# ASR 确定性失败集合：输入/响应/本地模型问题重试不会自愈，直接终态 FAILED，
# 避免每次重试重复完整下载与 FFmpeg 抽音频（D-045 M13）。
_DETERMINISTIC_ASR_ERRORS = frozenset({
    "ASR_INPUT_SIZE_INVALID",
    "ASR_INVALID_RESPONSE",
    "ASR_LOCAL_FAILED",
    "ASR_LOCAL_MODEL_NOT_FOUND",
    "ASR_LOCAL_MODEL_UNAVAILABLE",
    "ASR_LOCAL_PLATFORM_UNSUPPORTED",
    "ASR_LOCAL_DEPENDENCY_MISSING",
    "ASR_DISABLED",
})


def clean_and_segment(value: str, *, max_chars: int = 500) -> list[str]:
    normalized = re.sub(r"\s+", " ", value).strip()
    if not normalized:
        return []
    sentences = [
        part.strip() for part in re.split(r"(?<=[。！？!?；;])", normalized) if part.strip()
    ]
    segments: list[str] = []
    current = ""
    for sentence in sentences:
        if len(sentence) > max_chars:
            if current:
                segments.append(current)
                current = ""
            segments.extend(
                sentence[index : index + max_chars] for index in range(0, len(sentence), max_chars)
            )
            continue
        if current and len(current) + 1 + len(sentence) > max_chars:
            segments.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        segments.append(current)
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


def _context(db: Session, job: MediaJob) -> tuple[str, str, str, str, float | None] | None:
    row = db.execute(
        text(
            "SELECT v.status, v.object_key, ch.course_id, ch.title, v.duration_sec FROM videos v"
            " JOIN course_chapters ch ON ch.id = v.chapter_id WHERE v.id = :video_id"
        ),
        {"video_id": job.video_id},
    ).first()
    if row is None:
        return None
    duration = float(row[4]) if row[4] is not None else None
    return str(row[0]), str(row[1]), str(row[2]), str(row[3]), duration


def _clamp_segments(
    segments: list[TranscriptSegment], duration: float | None
) -> list[TranscriptSegment]:
    if duration is None or duration <= 0:
        return segments
    clamped: list[TranscriptSegment] = []
    for segment in segments:
        start = segment.start_sec
        end = segment.end_sec
        if start is None or end is None:
            clamped.append(segment)
            continue
        safe_start = min(max(start, 0.0), duration)
        safe_end = min(max(end, safe_start), duration)
        if safe_end <= safe_start:
            clamped.append(TranscriptSegment(segment.text))
        else:
            clamped.append(
                TranscriptSegment(segment.text, round(safe_start, 3), round(safe_end, 3))
            )
    return clamped


def _segment_payload(segment: TranscriptSegment) -> str | dict[str, object] | None:
    value = " ".join(segment.text.split())
    if not value:
        return None
    if segment.start_sec is None or segment.end_sec is None:
        return value
    return {
        "text": value,
        "startSec": segment.start_sec,
        "endSec": segment.end_sec,
    }


def process_transcription_job(db: Session, settings: Settings, job: MediaJob) -> None:
    try:
        db.refresh(job)
        if job.status != "RUNNING":
            return
    except InvalidRequestError:
        db.rollback()
        return
    if is_sensitive_job(db, job):
        fail_job(db, job.id, "SENSITIVE_AI_FORBIDDEN", permanent=True)
        return
    context = _context(db, job)
    if context is None:
        fail_job(db, job.id, "VIDEO_NOT_FOUND", permanent=True)
        return
    status, object_key, course_id, chapter_title, duration = context
    if status != "READY":
        fail_job(db, job.id, "VIDEO_NOT_READY", permanent=True)
        return

    temporary: tempfile.TemporaryDirectory[str] | None = None
    try:
        Path(settings.worker_temp_dir).mkdir(parents=True, exist_ok=True)
        temporary = tempfile.TemporaryDirectory(
            dir=settings.worker_temp_dir, prefix=f"asr-{job.id}-"
        )
        video = Path(temporary.name) / "input.mp4"
        audio = Path(temporary.name) / "audio.wav"
        download_object(settings, key=object_key, destination=video)
        extract_audio(video, audio)
        running, sensitive = lock_ai_job(db, job)
        if not running:
            return
        if sensitive:
            fail_job(db, job.id, "SENSITIVE_AI_FORBIDDEN", permanent=True)
            return
        # 持锁跨越 provider 外发、derived 写入和终态提交；敏感切换只能串行发生在
        # 本次处理之前或之后，随后由切换事务登记并清理派生对象。
        transcript_segments = transcribe_audio_segments(audio, settings)
        transcript_segments = _clamp_segments(transcript_segments, duration)
        segment_payloads = [_segment_payload(item) for item in transcript_segments]
        segment_payloads = [item for item in segment_payloads if item]
        if not segment_payloads:
            raise RuntimeError("TRANSCRIPT_EMPTY")
        payload = json.dumps(
            {
                "courseId": course_id,
                "videoId": job.video_id,
                "chapterTitle": chapter_title,
                "segments": segment_payloads,
            },
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
        key = f"derived/{course_id}/{job.video_id}/transcript.json"
        _client(settings).put_object(
            Bucket=settings.minio_bucket,
            Key=key,
            Body=payload,
            ContentType="application/json",
        )
        complete_job(db, job.id)
    except Exception as exc:
        db.rollback()
        logger.exception("transcription_failed", extra={"courseId": course_id, "jobId": job.id})
        running, sensitive = lock_ai_job(db, job)
        if not running or sensitive:
            db.rollback()
            return
        reason = str(exc) if isinstance(exc, ASRError) else type(exc).__name__
        permanent = isinstance(exc, ASRError) and str(exc) in _DETERMINISTIC_ASR_ERRORS
        fail_job(db, job.id, reason, permanent=permanent)
    finally:
        if temporary is not None:
            temporary.cleanup()
