"""超时上传与 MinIO 孤儿对象清理。"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any

import boto3
from botocore.client import ClientError
from botocore.config import Config
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import utc_now
from app.services.media_cleanup import write_operation_log

# 封面对象"先写对象后提交 DB"窗口的保护阈值：10 分钟内的新封面不按孤儿清理。
COVER_COMMIT_GUARD_SECONDS = 600

_REGISTRATION_ACTIONS = (
    "VIDEO_DELETE_CLEANUP",
    "UPLOAD_EXPIRED_CLEANUP",
    "VIDEO_FAILED_CLEANUP",
    "COURSE_SENSITIVE_CLEANUP",
)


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
    # MariaDB 在 REPEATABLE READ 下可能对“快照后已变化”的当前读报 1020。
    # 整轮回滚后重扫一次，确保 upload-complete 的提交不会被当成清理失败。
    for attempt in range(2):
        try:
            return _cleanup_expired_uploads_once(db, settings)
        except DBAPIError as exc:
            db.rollback()
            error_number = getattr(exc.orig, "args", (None,))[0]
            if error_number != 1020 or attempt == 1:
                raise
    return 0


def _cleanup_expired_uploads_once(db: Session, settings: Settings) -> int:
    cutoff = utc_now() - timedelta(hours=settings.worker_uploading_retention_hours)
    rows = (
        db.execute(
            text(
                "SELECT v.id, ch.course_id FROM videos v"
                " JOIN course_chapters ch ON ch.id = v.chapter_id"
                " WHERE v.status = 'UPLOADING' AND v.created_at <= :cutoff"
            ),
            {"cutoff": cutoff},
        )
        .mappings()
        .all()
    )
    now = utc_now()
    cleaned = 0
    try:
        for row in rows:
            course = (
                db.execute(
                    text("SELECT lecturer_id FROM courses WHERE id = :course_id FOR UPDATE"),
                    {"course_id": row["course_id"]},
                )
                .mappings()
                .first()
            )
            if course is None:
                continue
            # 锁序统一为 C→J→V。候选查询只是快照；下面全部使用当前读，避免把
            # upload-complete 已提交的新任务误取消，或把 PROCESSING/READY 视频置 FAILED。
            db.execute(
                text(
                    "SELECT id FROM media_jobs WHERE video_id = :video_id"
                    " AND status IN ('PENDING', 'RUNNING', 'RETRY_WAIT')"
                    " ORDER BY id FOR UPDATE"
                ),
                {"video_id": row["id"]},
            ).all()
            video = (
                db.execute(
                    text(
                        "SELECT status, object_key, size_bytes, created_at FROM videos"
                        " WHERE id = :video_id FOR UPDATE"
                    ),
                    {"video_id": row["id"]},
                )
                .mappings()
                .first()
            )
            if video is None or str(video["status"]) != "UPLOADING" or video["created_at"] > cutoff:
                continue
            updated = db.execute(
                text(
                    "UPDATE videos SET status = 'FAILED', failure_reason = 'UPLOAD_EXPIRED',"
                    " version = version + 1 WHERE id = :video_id AND status = 'UPLOADING'"
                    " AND created_at <= :cutoff"
                ),
                {"video_id": row["id"], "cutoff": cutoff},
            )
            if getattr(updated, "rowcount", 0) != 1:
                continue
            db.execute(
                text(
                    "UPDATE media_jobs SET status = 'CANCELLED',"
                    " started_at = COALESCE(started_at, :now), finished_at = :now,"
                    " updated_at = :now WHERE video_id = :video_id"
                    " AND status IN ('PENDING', 'RUNNING', 'RETRY_WAIT')"
                ),
                {"video_id": row["id"], "now": now},
            )
            write_operation_log(
                db,
                operator_id=str(course["lecturer_id"]),
                action="UPLOAD_EXPIRED_CLEANUP",
                target_type="video",
                target_id=str(row["id"]),
                detail={
                    "rawObjectKey": str(video["object_key"]),
                    "rawSizeBytes": int(video["size_bytes"]),
                    "quotaOwnerId": str(course["lecturer_id"]),
                    "retryable": True,
                },
                request_id="worker-upload-expiry",
            )
            cleaned += 1
        db.commit()
    except Exception:
        db.rollback()
        raise
    return cleaned


def _known_keys(db: Session) -> set[str]:
    rows = (
        db.execute(
            text(
                "SELECT object_key FROM videos WHERE status <> 'FAILED'"
                " UNION SELECT cover_object_key FROM courses WHERE cover_object_key IS NOT NULL"
            )
        )
        .scalars()
        .all()
    )
    return {str(key) for key in rows}


def _detail_time(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return _naive_utc(value)
    if isinstance(value, str):
        try:
            return _naive_utc(datetime.fromisoformat(value.replace("Z", "+00:00")))
        except ValueError:
            return None
    return None


def _format_utc(value: datetime) -> str:
    normalized = _naive_utc(value) or value
    return normalized.replace(tzinfo=UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _logged_cleanup_keys(db: Session) -> dict[str, datetime]:
    """返回仍待清理的登记键及其最近一次登记时间。

    成功清理和失效日志都绑定到具体登记代次；旧代次的成功记录不得抑制同键后续
    重新登记，否则敏感课程第二次切换后将永久残留重新生成的 derived 对象。
    """
    confirmed: set[tuple[str, datetime]] = set()
    for value in db.execute(
        text("SELECT detail_json FROM operation_logs WHERE action = 'OBJECT_CLEANUP_SUCCEEDED'")
    ).scalars():
        detail = json.loads(str(value))
        key = detail.get("objectKey")
        registered_at = _detail_time(detail.get("registeredAt"))
        if isinstance(key, str) and registered_at is not None:
            confirmed.add((key, registered_at))

    invalidated: set[tuple[str, datetime]] = set()
    for value, created_at in db.execute(
        text(
            "SELECT detail_json, created_at FROM operation_logs"
            " WHERE action = 'OBJECT_CLEANUP_KEY_INVALIDATED'"
        )
    ).all():
        detail = json.loads(str(value))
        key = detail.get("objectKey")
        registered_at = _detail_time(detail.get("registeredAt")) or _naive_utc(created_at)
        if isinstance(key, str) and registered_at is not None:
            invalidated.add((key, registered_at))

    pending: dict[str, datetime] = {}
    for value, created_at in db.execute(
        text(
            "SELECT detail_json, created_at FROM operation_logs"
            f" WHERE action IN ({', '.join(repr(action) for action in _REGISTRATION_ACTIONS)})"
            " ORDER BY created_at"
        )
    ).all():
        registered_at = _naive_utc(created_at)
        if registered_at is None:
            continue
        detail = json.loads(str(value))
        candidates: list[str] = []
        raw = detail.get("rawObjectKey")
        if isinstance(raw, str):
            candidates.append(raw)
        derived = detail.get("derivedObjectKeys", [])
        if isinstance(derived, list):
            candidates.extend(key for key in derived if isinstance(key, str))
        for key in candidates:
            if (key, registered_at) in confirmed:
                continue
            if any(
                item_key == key and item_at >= registered_at for item_key, item_at in invalidated
            ):
                continue
            if key not in pending or registered_at > pending[key]:
                pending[key] = registered_at
    return pending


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
    registered_at: datetime | None = None,
) -> None:
    operator_id = _operator_for_key(db, key)
    if operator_id is None:
        return
    detail: dict[str, object] = {
        "objectKey": key,
        "retryable": not success,
        "error": error,
    }
    if registered_at is not None:
        detail["registeredAt"] = _format_utc(registered_at)
    write_operation_log(
        db,
        operator_id=operator_id,
        action="OBJECT_CLEANUP_SUCCEEDED" if success else "OBJECT_CLEANUP_RETRY",
        target_type="object",
        target_id=key[:36],
        detail=detail,
        request_id="worker-object-cleanup",
    )
    # S3 删除已生效且不可回滚：逐键提交，避免后续异常触发整体 rollback 时丢失
    # 成功记录，导致 video_quota 永远无法释放该对象的字节数。
    db.commit()


def _log_invalidated(db: Session, key: str, registered_at: datetime) -> None:
    operator_id = _operator_for_key(db, key)
    if operator_id is None:
        # 无法归属时不写日志；下次运行会按 LastModified 继续跳过该键（幂等安全）。
        return
    write_operation_log(
        db,
        operator_id=operator_id,
        action="OBJECT_CLEANUP_KEY_INVALIDATED",
        target_type="object",
        target_id=key[:36],
        detail={
            "objectKey": key,
            "registeredAt": _format_utc(registered_at),
            "reason": "OBJECT_RECREATED",
        },
        request_id="worker-object-cleanup",
    )


def _naive_utc(value: Any) -> datetime | None:
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is None:
        return value
    return value.astimezone(UTC).replace(tzinfo=None)


def cleanup_orphan_objects(
    db: Session,
    settings: Settings,
    *,
    client: Any | None = None,
) -> dict[str, int]:
    s3 = client or _client(settings)
    known = _known_keys(db)
    logged = _logged_cleanup_keys(db)
    raw_cutoff = utc_now() - timedelta(hours=settings.worker_uploading_retention_hours)
    cover_cutoff = utc_now() - timedelta(seconds=COVER_COMMIT_GUARD_SECONDS)
    result = {"deleted": 0, "retry": 0, "skippedDerived": 0}
    processed: set[str] = set()
    invalidated_now: set[str] = set()

    def invalidate(key: str, registered_at: datetime) -> None:
        result["skippedDerived"] += 1
        _log_invalidated(db, key, registered_at)
        invalidated_now.add(key)

    def delete(
        key: str,
        *,
        registered_at: datetime | None = None,
        listed_modified: datetime | None = None,
        derived: bool = False,
    ) -> None:
        if registered_at is not None:
            latest = _logged_cleanup_keys(db).get(key)
            if latest != registered_at:
                if latest is not None and latest > registered_at:
                    invalidate(key, registered_at)
                return
            if derived:
                head_object = getattr(s3, "head_object", None)
                if head_object is not None:
                    try:
                        head = head_object(Bucket=settings.minio_bucket, Key=key)
                    except ClientError as exc:
                        code = str(exc.response.get("Error", {}).get("Code", ""))
                        if code in {"404", "NoSuchKey", "NotFound"}:
                            result["deleted"] += 1
                            _log_result(
                                db,
                                key=key,
                                success=True,
                                error=None,
                                registered_at=registered_at,
                            )
                            return
                        result["retry"] += 1
                        _log_result(
                            db,
                            key=key,
                            success=False,
                            error=str(exc),
                            registered_at=registered_at,
                        )
                        return
                    current_modified = _naive_utc(head.get("LastModified"))
                    if current_modified is not None and (
                        current_modified > registered_at
                        or (listed_modified is not None and current_modified != listed_modified)
                    ):
                        invalidate(key, registered_at)
                        return
        try:
            # S3 DELETE 幂等；对象本就不存在也返回成功，可作为配额释放确认。
            s3.delete_object(Bucket=settings.minio_bucket, Key=key)
        except ClientError as exc:
            result["retry"] += 1
            _log_result(
                db,
                key=key,
                success=False,
                error=str(exc),
                registered_at=registered_at,
            )
        else:
            result["deleted"] += 1
            _log_result(
                db,
                key=key,
                success=True,
                error=None,
                registered_at=registered_at,
            )

    def last_modified(item: dict[str, Any]) -> datetime | None:
        return _naive_utc(item.get("LastModified"))

    for prefix in ("raw/", "derived/", "covers/"):
        pages = s3.get_paginator("list_objects_v2").paginate(
            Bucket=settings.minio_bucket, Prefix=prefix
        )
        for page in pages:
            for item in page.get("Contents", []):
                key = str(item["Key"])
                modified_at = last_modified(item)
                if key in known or key in processed:
                    continue
                if prefix == "derived/":
                    registered_at = logged.get(key)
                    if registered_at is None:
                        result["skippedDerived"] += 1
                        continue
                    # 登记后对象被重建（如敏感切回 NORMAL 后重新转写）：跳过并失效登记，
                    # 防止日清任务删除新生成的派生对象。
                    if modified_at is not None and modified_at > registered_at:
                        invalidate(key, registered_at)
                        continue
                    processed.add(key)
                    delete(
                        key,
                        registered_at=registered_at,
                        listed_modified=modified_at,
                        derived=True,
                    )
                    continue
                # raw/：仅删除已登记（janitor 超时登记）或早于上传保留期的对象，
                # 防止清理快照与并发新上传竞态误删刚上传的对象。
                if prefix == "raw/":
                    if key not in logged and modified_at is not None and modified_at > raw_cutoff:
                        continue
                    processed.add(key)
                    delete(key, registered_at=logged.get(key))
                    continue
                # covers/：仅删除已登记或早于提交保护窗口的对象，
                # 防止 Worker 写封面后、DB 提交前被另一轮清理误删。
                if key not in logged and modified_at is not None and modified_at > cover_cutoff:
                    continue
                processed.add(key)
                delete(key, registered_at=logged.get(key))

    # 已登记但列表中没有的对象也要幂等确认，避免 FAILED/已删除视频永久占用配额。
    # 本轮判定为"登记后已重建"的键不算未列出对象，不得删除。
    for key in sorted(set(logged) - known - processed - invalidated_now):
        processed.add(key)
        delete(
            key,
            registered_at=logged[key],
            derived=key.startswith("derived/"),
        )
    db.commit()
    return result
