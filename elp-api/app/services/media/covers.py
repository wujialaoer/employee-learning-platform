"""首个有效视频的异步封面提取、上传与课程字段回写。"""

from __future__ import annotations

import logging
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import InvalidRequestError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.storage import get_s3_client
from app.models.media_job import MediaJob
from app.services.media.ffmpeg import download_object
from app.services.media_queue import claimed_attempt, complete_job, fail_job

logger = logging.getLogger(__name__)


def _client(settings: Settings) -> Any:
    return get_s3_client(settings, public=False)


def _context(db: Session, course_id: str) -> tuple[str, int, str, str | None] | None:
    row = db.execute(
        text(
            "SELECT status, version, cover_status, cover_object_key FROM courses"
            " WHERE id = :course_id"
        ),
        {"course_id": course_id},
    ).first()
    return None if row is None else (str(row[0]), int(row[1]), str(row[2]), row[3])


def _first_video(db: Session, course_id: str) -> tuple[str, str] | None:
    row = db.execute(
        text(
            "SELECT v.id, v.object_key FROM videos v"
            " JOIN course_chapters ch ON ch.id = v.chapter_id"
            " WHERE ch.course_id = :course_id AND ch.enabled = 1 AND v.enabled = 1"
            "   AND v.status = 'READY' ORDER BY ch.sort_order, v.sort_order, v.id LIMIT 1"
        ),
        {"course_id": course_id},
    ).first()
    return None if row is None else (str(row[0]), str(row[1]))


def _extract(source: Path, destination: Path) -> None:
    result = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-ss",
            "0.2",
            "-i",
            str(source),
            "-frames:v",
            "1",
            "-vf",
            "scale=1280:-2",
            "-q:v",
            "2",
            str(destination),
        ],
        capture_output=True,
        timeout=120,
        check=False,
    )
    if result.returncode != 0 or not destination.exists():
        raise RuntimeError("COVER_EXTRACT_FAILED")


def _placeholder(db: Session, course_id: str) -> None:
    db.execute(
        text(
            "UPDATE courses SET cover_status = 'PLACEHOLDER', cover_object_key = NULL,"
            " source_video_id = NULL WHERE id = :course_id AND cover_status = 'PENDING'"
        ),
        {"course_id": course_id},
    )
    db.commit()


def process_cover_job(db: Session, settings: Settings, job: MediaJob) -> None:
    try:
        db.refresh(job)
        if job.status != "RUNNING" or job.course_id is None:
            return
    except InvalidRequestError:
        db.rollback()
        return
    attempt = claimed_attempt(job)
    course_id = job.course_id
    context = _context(db, course_id)
    if context is None:
        fail_job(db, job.id, "COURSE_NOT_FOUND", permanent=True, attempt_count=attempt)
        return
    first = _first_video(db, course_id)
    if first is None:
        if complete_job(db, job.id, attempt_count=attempt):
            _placeholder(db, course_id)
        return

    video_id, object_key = first
    temporary: tempfile.TemporaryDirectory[str] | None = None
    try:
        Path(settings.worker_temp_dir).mkdir(parents=True, exist_ok=True)
        temporary = tempfile.TemporaryDirectory(
            dir=settings.worker_temp_dir, prefix=f"cover-{job.id}-"
        )
        source = Path(temporary.name) / "input.mp4"
        cover = Path(temporary.name) / "cover.jpg"
        download_object(settings, key=object_key, destination=source)
        _extract(source, cover)
        course_version = int(context[1])
        cover_key = f"covers/{course_id}/{video_id}/{course_version}.jpg"
        _client(settings).put_object(
            Bucket=settings.minio_bucket,
            Key=cover_key,
            Body=cover.read_bytes(),
            ContentType="image/jpeg",
        )
        # 二阶段行锁（C -> J）：确认租约 attempt 未被回收重领且首有效视频与版本未漂移，
        # 避免租约过期后的慢 Worker 覆盖新版本的有效封面。
        locked_course = db.execute(
            text("SELECT version FROM courses WHERE id = :course_id FOR UPDATE"),
            {"course_id": course_id},
        ).first()
        locked_job = db.execute(
            text("SELECT status, attempt_count FROM media_jobs WHERE id = :job_id FOR UPDATE"),
            {"job_id": job.id},
        ).first()
        if (
            locked_course is None
            or locked_job is None
            or str(locked_job[0]) != "RUNNING"
            or int(locked_job[1]) != attempt
        ):
            db.rollback()
            return
        current_first = _first_video(db, course_id)
        if (
            current_first is None
            or current_first[0] != video_id
            or int(locked_course[0]) != course_version
        ):
            db.rollback()
            complete_job(db, job.id, attempt_count=attempt)
            return
        db.execute(
            text(
                "UPDATE courses SET cover_status = 'READY', cover_object_key = :cover_key,"
                " source_video_id = :video_id WHERE id = :course_id"
            ),
            {"cover_key": cover_key, "video_id": video_id, "course_id": course_id},
        )
        complete_job(db, job.id, attempt_count=attempt)
    except Exception:
        db.rollback()
        logger.exception("cover_extract_failed", extra={"courseId": course_id, "jobId": job.id})
        if fail_job(db, job.id, "COVER_EXTRACT_FAILED", attempt_count=attempt):
            _placeholder(db, course_id)
    finally:
        if temporary is not None:
            temporary.cleanup()
