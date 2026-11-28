"""异步视频元数据处理：流式下载、ffprobe、READY 写入与下游任务。"""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.media_job import MediaJob
from app.services.media.ffmpeg import MediaMetadataError, download_object, probe_video
from app.services.media_cleanup import schedule_refresh_jobs, write_operation_log
from app.services.media_queue import complete_job, fail_job

logger = logging.getLogger(__name__)


def _video_context(db: Session, job: MediaJob) -> tuple[str, str, str, str] | None:
    row = db.execute(
        text(
            "SELECT v.id, v.status, v.object_key, c.id AS course_id FROM videos v"
            " JOIN course_chapters ch ON ch.id = v.chapter_id"
            " JOIN courses c ON c.id = ch.course_id WHERE v.id = :video_id"
        ),
        {"video_id": job.video_id},
    ).first()
    return None if row is None else (
        str(row[0]), str(row[1]), str(row[2]), str(row[3])
    )


def _mark_failed(db: Session, video_id: str, reason: str) -> None:
    result = db.execute(
        text(
            "UPDATE videos SET status = 'FAILED', failure_reason = :reason,"
            " version = version + 1 WHERE id = :video_id"
            "   AND status NOT IN ('READY', 'FAILED')"
        ),
        {"video_id": video_id, "reason": reason},
    )
    if getattr(result, "rowcount", 0):
        retained = db.execute(
            text(
                "SELECT v.object_key, v.size_bytes, c.lecturer_id FROM videos v"
                " JOIN course_chapters ch ON ch.id = v.chapter_id"
                " JOIN courses c ON c.id = ch.course_id WHERE v.id = :video_id"
            ),
            {"video_id": video_id},
        ).mappings().one()
        write_operation_log(
            db,
            operator_id=str(retained["lecturer_id"]),
            action="VIDEO_FAILED_CLEANUP",
            target_type="video",
            target_id=video_id,
            detail={
                "rawObjectKey": str(retained["object_key"]),
                "rawSizeBytes": int(retained["size_bytes"]),
                "quotaOwnerId": str(retained["lecturer_id"]),
                "retryable": True,
                "storageDeleted": False,
            },
            request_id="worker-video-metadata-failure",
        )
    db.commit()


def process_metadata_job(db: Session, settings: Settings, job: MediaJob) -> None:
    db.refresh(job)
    if job.status != "RUNNING":
        return
    context = _video_context(db, job)
    if context is None:
        fail_job(db, job.id, "VIDEO_NOT_FOUND", permanent=True)
        return
    video_id, status, object_key, course_id = context
    if status == "READY":
        schedule_refresh_jobs(db, course_id)
        complete_job(db, job.id)
        return
    if status != "PROCESSING":
        fail_job(db, job.id, "VIDEO_NOT_PROCESSING", permanent=True)
        return

    temporary: tempfile.TemporaryDirectory[str] | None = None
    try:
        Path(settings.worker_temp_dir).mkdir(parents=True, exist_ok=True)
        temporary = tempfile.TemporaryDirectory(
            dir=settings.worker_temp_dir, prefix=f"metadata-{job.id}-"
        )
        source = Path(temporary.name) / "input.mp4"
        download_object(settings, key=object_key, destination=source)
        metadata = probe_video(source)
        db.execute(
            text(
                "UPDATE videos SET status = 'READY', duration_sec = :duration,"
                " width = :width, height = :height, failure_reason = NULL,"
                " version = version + 1 WHERE id = :video_id AND status = 'PROCESSING'"
            ),
            {
                "video_id": video_id,
                "duration": metadata.durationSec,
                "width": metadata.width,
                "height": metadata.height,
            },
        )
        schedule_refresh_jobs(db, course_id)
        complete_job(db, job.id)
    except Exception as exc:
        logger.exception("video_metadata_failed", extra={"videoId": video_id, "jobId": job.id})
        db.rollback()
        reason = str(exc) if isinstance(exc, MediaMetadataError) else "MEDIA_PROCESSING_FAILED"
        current = db.execute(
            text("SELECT status FROM videos WHERE id = :video_id"), {"video_id": video_id}
        ).scalar_one_or_none()
        if current != "READY":
            _mark_failed(db, video_id, reason)
        fail_job(db, job.id, reason, permanent=isinstance(exc, MediaMetadataError))
    finally:
        if temporary is not None:
            temporary.cleanup()
