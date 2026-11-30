"""课程资源删除时的数据库清理与异步对象清理日志。"""

from __future__ import annotations

import json
import logging
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.security import utc_now

logger = logging.getLogger(__name__)


def derived_object_keys(course_id: str, video_id: str) -> list[str]:
    return [
        f"derived/{course_id}/{video_id}/audio.mp3",
        f"derived/{course_id}/{video_id}/transcript.json",
        f"derived/{course_id}/summary.json",
        f"derived/{course_id}/predefined-qa.json",
    ]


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
            "derivedObjectKeys": derived_object_keys(course_id, video_id),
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
    """课程变化后取消旧课程级任务，并为全部有效 READY 视频调度 ASR。"""
    # 与敏感切换、AI Worker 使用同一课程行锁；当前读避免 REPEATABLE READ 快照竞态。
    course = (
        db.execute(
            text("SELECT version, sensitivity FROM courses WHERE id = :course_id FOR UPDATE"),
            {"course_id": course_id},
        )
        .mappings()
        .one()
    )
    content_version = int(course["version"])
    now = utc_now()
    if str(course["sensitivity"]) != "SENSITIVE":
        # 课程内容版本变化后立即使旧摘要/预置问答失效。实时问答只读取 READY 行，
        # 因此无需修改其实现即可避免在新任务启动前继续降级使用旧 QA。
        db.execute(
            text(
                "UPDATE learning_assist_contents SET status = 'PENDING', summary = NULL,"
                " predefined_qa_json = NULL, source_version = :version, generated_at = NULL,"
                " failure_reason = NULL, version = version + 1, updated_at = :now"
                " WHERE course_id = :course_id AND source_version <> :version"
            ),
            {"course_id": course_id, "version": content_version, "now": now},
        )
    db.execute(
        text(
            "UPDATE media_jobs SET status = 'CANCELLED',"
            " started_at = COALESCE(started_at, :now), finished_at = :now, updated_at = :now"
            " WHERE course_id = :course_id AND type IN ('COVER_EXTRACT', 'LEARNING_ASSIST')"
            "   AND status IN ('PENDING', 'RUNNING', 'RETRY_WAIT')"
        ),
        {"course_id": course_id, "now": now},
    )
    videos = (
        db.execute(
            text(
                "SELECT v.id, v.version FROM videos v"
                " JOIN course_chapters ch ON ch.id = v.chapter_id"
                " WHERE ch.course_id = :course_id AND ch.enabled = 1 AND v.enabled = 1"
                "   AND v.status = 'READY' ORDER BY ch.sort_order, v.sort_order, v.id"
            ),
            {"course_id": course_id},
        )
        .mappings()
        .all()
    )
    if not videos:
        return
    first_video = videos[0]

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
    if str(course["sensitivity"]) == "SENSITIVE":
        return

    # ASR 以视频版本去重；FAILED/CANCELLED 终态后允许创建同版本新任务，不复活历史任务。
    for video in videos:
        db.execute(
            text(
                "INSERT INTO media_jobs"
                " (id, type, course_id, video_id, resource_id, content_version, status,"
                "  created_at, updated_at)"
                " SELECT :id, 'ASR', NULL, :video_id, :video_id, :version, 'PENDING', :now, :now"
                " WHERE NOT EXISTS (SELECT 1 FROM media_jobs"
                "                   WHERE video_id = :video_id AND type = 'ASR'"
                "                     AND content_version = :version"
                "                     AND status IN"
                " ('PENDING', 'RUNNING', 'RETRY_WAIT', 'SUCCEEDED'))"
            ),
            {
                "id": str(uuid4()),
                "video_id": str(video["id"]),
                "version": int(video["version"]),
                "now": now,
            },
        )
    db.execute(
        text(
            "INSERT INTO media_jobs"
            " (id, type, course_id, video_id, resource_id, content_version, status,"
            "  created_at, updated_at)"
            " SELECT :id, 'LEARNING_ASSIST', :course_id, NULL, :course_id, :version, 'PENDING',"
            "        :now, :now"
            " WHERE NOT EXISTS (SELECT 1 FROM media_jobs"
            "                   WHERE course_id = :course_id AND type = 'LEARNING_ASSIST'"
            "                     AND content_version = :version"
            "                     AND status IN"
            " ('PENDING', 'RUNNING', 'RETRY_WAIT', 'SUCCEEDED'))"
        ),
        {
            "id": str(uuid4()),
            "course_id": course_id,
            "version": content_version,
            "now": now,
        },
    )
