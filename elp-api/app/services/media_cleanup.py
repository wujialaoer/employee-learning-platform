"""课程资源删除时的数据库清理、异步对象清理日志与自动封面任务调度（1222 核心闭环）。"""

from __future__ import annotations

import json
import logging
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.security import utc_now

logger = logging.getLogger(__name__)


def write_operation_log(
    db: Session,
    *,
    operator_id: str,
    action: str,
    target_type: str,
    target_id: str,
    detail: dict[str, object],
    request_id: str,
) -> None:
    db.execute(
        text(
            "INSERT INTO operation_logs"
            " (id, operator_id, action, target_type, target_id, detail_json, request_id,"
            "  created_at)"
            " VALUES (:id, :operator_id, :action, :target_type, :target_id, :detail_json,"
            "         :request_id, :created_at)"
        ),
        {
            "id": str(uuid4()),
            "operator_id": operator_id,
            "action": action,
            "target_type": target_type,
            "target_id": target_id,
            "detail_json": json.dumps(detail, ensure_ascii=False, separators=(",", ":")),
            "request_id": request_id,
            "created_at": utc_now(),
        },
    )
    logger.info(
        "audit_write_accepted",
        extra={
            "actorId": operator_id,
            "action": action,
            "resourceType": target_type,
            "resourceId": target_id,
            "requestId": request_id,
            "result": "ACCEPTED",
        },
    )


def cleanup_video(
    db: Session,
    *,
    course_id: str,
    video_id: str,
    object_key: str,
    operator_id: str,
    request_id: str,
) -> None:
    now = utc_now()
    db.execute(
        text(
            "UPDATE media_jobs"
            "   SET status = 'CANCELLED', started_at = COALESCE(started_at, :now),"
            "       finished_at = :now"
            " WHERE video_id = :video_id AND status IN ('PENDING', 'RUNNING', 'RETRY_WAIT')"
        ),
        {"video_id": video_id, "now": now},
    )
    db.execute(text("DELETE FROM media_jobs WHERE video_id = :video_id"), {"video_id": video_id})
    db.execute(
        text(
            "UPDATE courses SET source_video_id = NULL, cover_status = 'PLACEHOLDER',"
            " cover_object_key = NULL WHERE id = :course_id AND source_video_id = :video_id"
        ),
        {"course_id": course_id, "video_id": video_id},
    )
    retained = (
        db.execute(
            text(
                "SELECT v.size_bytes, c.lecturer_id FROM videos v"
                " JOIN course_chapters ch ON ch.id = v.chapter_id"
                " JOIN courses c ON c.id = ch.course_id WHERE v.id = :video_id"
            ),
            {"video_id": video_id},
        )
        .mappings()
        .one()
    )
    write_operation_log(
        db,
        operator_id=operator_id,
        action="VIDEO_DELETE_CLEANUP",
        target_type="video",
        target_id=video_id,
        detail={
            "courseId": course_id,
            "rawObjectKey": object_key,
            "rawSizeBytes": int(retained["size_bytes"]),
            "quotaOwnerId": str(retained["lecturer_id"]),
            "retryable": True,
            "storageDeleted": False,
        },
        request_id=request_id,
    )
    db.execute(text("DELETE FROM videos WHERE id = :video_id"), {"video_id": video_id})


def cleanup_chapter(
    db: Session,
    *,
    course_id: str,
    chapter_id: str,
    operator_id: str,
    request_id: str,
) -> None:
    videos = (
        db.execute(
            text("SELECT id, object_key FROM videos WHERE chapter_id = :chapter_id"),
            {"chapter_id": chapter_id},
        )
        .mappings()
        .all()
    )
    for video in videos:
        cleanup_video(
            db,
            course_id=course_id,
            video_id=str(video["id"]),
            object_key=str(video["object_key"]),
            operator_id=operator_id,
            request_id=request_id,
        )
    write_operation_log(
        db,
        operator_id=operator_id,
        action="CHAPTER_DELETE_CLEANUP",
        target_type="chapter",
        target_id=chapter_id,
        detail={"courseId": course_id, "videoCount": len(videos), "retryable": True},
        request_id=request_id,
    )
    db.execute(
        text("DELETE FROM course_chapters WHERE id = :chapter_id"),
        {"chapter_id": chapter_id},
    )


def schedule_refresh_jobs(db: Session, course_id: str) -> None:
    """课程变化后取消旧自动封面任务，并为首个有效 READY 视频调度 COVER_EXTRACT。"""
    course = (
        db.execute(
            text("SELECT version FROM courses WHERE id = :course_id FOR UPDATE"),
            {"course_id": course_id},
        )
        .mappings()
        .one()
    )
    content_version = int(course["version"])
    now = utc_now()
    db.execute(
        text(
            "UPDATE media_jobs SET status = 'CANCELLED',"
            " started_at = COALESCE(started_at, :now), finished_at = :now, updated_at = :now"
            " WHERE course_id = :course_id AND type = 'COVER_EXTRACT'"
            "   AND status IN ('PENDING', 'RUNNING', 'RETRY_WAIT')"
        ),
        {"course_id": course_id, "now": now},
    )
    first_video = (
        db.execute(
            text(
                "SELECT v.id FROM videos v"
                " JOIN course_chapters ch ON ch.id = v.chapter_id"
                " WHERE ch.course_id = :course_id AND ch.enabled = 1 AND v.enabled = 1"
                "   AND v.status = 'READY' ORDER BY ch.sort_order, v.sort_order, v.id LIMIT 1"
            ),
            {"course_id": course_id},
        )
        .mappings()
        .first()
    )
    if first_video is None:
        return

    db.execute(
        text(
            "INSERT INTO media_jobs"
            " (id, type, course_id, video_id, resource_id, content_version, status,"
            "  created_at, updated_at)"
            " SELECT :id, 'COVER_EXTRACT', :course_id, :video_id, :course_id, :version, 'PENDING',"
            "        :now, :now"
            " WHERE NOT EXISTS (SELECT 1 FROM media_jobs"
            "                   WHERE course_id = :course_id AND type = 'COVER_EXTRACT'"
            "                     AND content_version = :version"
            "                     AND status IN"
            " ('PENDING', 'RUNNING', 'RETRY_WAIT', 'SUCCEEDED'))"
        ),
        {
            "id": str(uuid4()),
            "course_id": course_id,
            "video_id": str(first_video["id"]),
            "version": content_version,
            "now": now,
        },
    )
