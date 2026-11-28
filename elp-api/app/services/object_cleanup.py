"""超时上传与 MinIO 孤儿对象清理。"""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

import boto3
from botocore.client import ClientError
from botocore.config import Config
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import utc_now
from app.services.media_cleanup import write_operation_log


def _client(settings: Settings) -> Any:
    return boto3.client(
        "s3",
        endpoint_url=settings.minio_internal_endpoint,
        aws_access_key_id=settings.minio_access_key,
        aws_secret_access_key=settings.minio_secret_key,
        region_name=settings.minio_region,
        config=Config(signature_version="s3v4"),
    )


def cleanup_expired_uploads(db: Session, settings: Settings) -> int:
    cutoff = utc_now() - timedelta(hours=settings.worker_uploading_retention_hours)
    rows = db.execute(
        text(
            "SELECT v.id, ch.course_id, v.object_key, v.size_bytes, c.lecturer_id FROM videos v"
            " JOIN course_chapters ch ON ch.id = v.chapter_id"
            " JOIN courses c ON c.id = ch.course_id"
            " WHERE v.status = 'UPLOADING' AND v.created_at <= :cutoff"
        ),
        {"cutoff": cutoff},
    ).mappings().all()
    now = utc_now()
    for row in rows:
        db.execute(
            text(
                "UPDATE media_jobs SET status = 'CANCELLED',"
                " started_at = COALESCE(started_at, :now), finished_at = :now"
                " WHERE video_id = :video_id AND status IN ('PENDING', 'RUNNING', 'RETRY_WAIT')"
            ),
            {"video_id": row["id"], "now": now},
        )
        db.execute(
            text(
                "UPDATE videos SET status = 'FAILED', failure_reason = 'UPLOAD_EXPIRED',"
                " version = version + 1 WHERE id = :video_id"
            ),
            {"video_id": row["id"]},
        )
        write_operation_log(
            db,
            operator_id=str(row["lecturer_id"]),
            action="UPLOAD_EXPIRED_CLEANUP",
            target_type="video",
            target_id=str(row["id"]),
            detail={
                "rawObjectKey": str(row["object_key"]),
                "rawSizeBytes": int(row["size_bytes"]),
                "quotaOwnerId": str(row["lecturer_id"]),
                "retryable": True,
            },
            request_id="worker-upload-expiry",
        )
    db.commit()
    return len(rows)


def _known_keys(db: Session) -> set[str]:
    rows = db.execute(
        text(
            "SELECT object_key FROM videos WHERE status <> 'FAILED'"
            " UNION SELECT cover_object_key FROM courses WHERE cover_object_key IS NOT NULL"
        )
    ).scalars().all()
    return {str(key) for key in rows}


def _logged_cleanup_keys(db: Session) -> set[str]:
    rows = db.execute(
        text(
            "SELECT detail_json FROM operation_logs"
            " WHERE action IN ("
            "   'VIDEO_DELETE_CLEANUP', 'UPLOAD_EXPIRED_CLEANUP', 'VIDEO_FAILED_CLEANUP',"
            "   'COURSE_SENSITIVE_CLEANUP')"
        )
    ).scalars().all()
    confirmed = {
        str(value)
        for value in db.execute(
            text(
                "SELECT JSON_UNQUOTE(JSON_EXTRACT(detail_json, '$.objectKey'))"
                " FROM operation_logs WHERE action = 'OBJECT_CLEANUP_SUCCEEDED'"
            )
        ).scalars()
        if value is not None
    }
    keys: set[str] = set()
    for value in rows:
        detail = json.loads(str(value))
        raw = detail.get("rawObjectKey")
        if isinstance(raw, str) and raw not in confirmed:
            keys.add(raw)
        derived = detail.get("derivedObjectKeys", [])
        if isinstance(derived, list):
            keys.update(
                key for key in derived if isinstance(key, str) and key not in confirmed
            )
    return keys


def _operator_for_key(db: Session, key: str) -> str | None:
    parts = key.split("/")
    if len(parts) >= 2 and parts[0] == "raw":
        user = db.execute(
            text("SELECT id FROM users WHERE id = :user_id"), {"user_id": parts[1]}
        ).scalar_one_or_none()
        if user is not None:
            return str(user)
    if len(parts) >= 2:
        lecturer = db.execute(
            text("SELECT lecturer_id FROM courses WHERE id = :course_id"),
            {"course_id": parts[1]},
        ).scalar_one_or_none()
        if lecturer is not None:
            return str(lecturer)
    owner = db.execute(
        text(
            "SELECT c.lecturer_id FROM videos v"
            " JOIN course_chapters ch ON ch.id = v.chapter_id"
            " JOIN courses c ON c.id = ch.course_id WHERE v.object_key = :key"
        ),
        {"key": key},
    ).scalar_one_or_none()
    if owner is not None:
        return str(owner)
    # 视频行已删除时从清理登记恢复配额归属，兼容测试或历史对象键格式。
    owner = db.execute(
        text(
            "SELECT COALESCE(JSON_UNQUOTE(JSON_EXTRACT(detail_json, '$.quotaOwnerId')),"
            "                operator_id)"
            " FROM operation_logs"
            " WHERE action IN ("
            "   'VIDEO_DELETE_CLEANUP', 'UPLOAD_EXPIRED_CLEANUP', 'VIDEO_FAILED_CLEANUP')"
            "   AND JSON_UNQUOTE(JSON_EXTRACT(detail_json, '$.rawObjectKey')) = :key"
            " LIMIT 1"
        ),
        {"key": key},
    ).scalar_one_or_none()
    return None if owner is None else str(owner)


def _log_result(
    db: Session,
    *,
    key: str,
    success: bool,
    error: str | None,
) -> None:
    operator_id = _operator_for_key(db, key)
    if operator_id is None:
        return
    write_operation_log(
        db,
        operator_id=operator_id,
        action="OBJECT_CLEANUP_SUCCEEDED" if success else "OBJECT_CLEANUP_RETRY",
        target_type="object",
        target_id=key[:36],
        detail={"objectKey": key, "retryable": not success, "error": error},
        request_id="worker-object-cleanup",
    )


def cleanup_orphan_objects(
    db: Session,
    settings: Settings,
    *,
    client: Any | None = None,
) -> dict[str, int]:
    s3 = client or _client(settings)
    known = _known_keys(db)
    logged = _logged_cleanup_keys(db)
    result = {"deleted": 0, "retry": 0, "skippedDerived": 0}
    processed: set[str] = set()

    def delete(key: str) -> None:
        try:
            # S3 DELETE 幂等；对象本就不存在也返回成功，可作为配额释放确认。
            s3.delete_object(Bucket=settings.minio_bucket, Key=key)
        except ClientError as exc:
            result["retry"] += 1
            _log_result(db, key=key, success=False, error=str(exc))
        else:
            result["deleted"] += 1
            _log_result(db, key=key, success=True, error=None)

    for prefix in ("raw/", "derived/", "covers/"):
        pages = s3.get_paginator("list_objects_v2").paginate(
            Bucket=settings.minio_bucket, Prefix=prefix
        )
        for page in pages:
            for item in page.get("Contents", []):
                key = str(item["Key"])
                if key in known or key in processed:
                    continue
                if prefix == "derived/" and key not in logged:
                    result["skippedDerived"] += 1
                    continue
                processed.add(key)
                delete(key)

    # 已登记但列表中没有的对象也要幂等确认，避免 FAILED/已删除视频永久占用配额。
    for key in sorted(logged - known - processed):
        processed.add(key)
        delete(key)
    db.commit()
    return result
