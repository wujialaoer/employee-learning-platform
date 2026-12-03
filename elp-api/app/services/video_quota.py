"""原始视频配额计算与原子预占前的容量校验。"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.services.session import AuthError


@dataclass(frozen=True)
class VideoQuotaSnapshot:
    quotaBytes: int
    usedBytes: int


def used_bytes(db: Session, user_id: str) -> int:
    """统计讲师仍占用的原始对象字节。

    FAILED 或已删除数据库行都不代表对象已删除；只有 ``OBJECT_CLEANUP_SUCCEEDED``
    确认 MinIO 删除成功（或对象本就不存在）后才释放配额。清理登记使用现有
    ``operation_logs.detail_json``，无需增加数据库字段。
    """
    row = db.execute(
        text(
            "SELECT COALESCE(SUM(retained.size_bytes), 0) FROM ("
            " SELECT v.size_bytes FROM videos v"
            " JOIN course_chapters ch ON ch.id = v.chapter_id"
            " JOIN courses c ON c.id = ch.course_id"
            " WHERE c.lecturer_id = :user_id"
            "   AND NOT (v.status = 'FAILED' AND EXISTS ("
            "     SELECT 1 FROM operation_logs cleaned"
            "     WHERE cleaned.action = 'OBJECT_CLEANUP_SUCCEEDED'"
            "       AND JSON_UNQUOTE(JSON_EXTRACT(cleaned.detail_json, '$.objectKey'))"
            "           = v.object_key))"
            " UNION ALL"
            " SELECT CAST(JSON_UNQUOTE(JSON_EXTRACT(log.detail_json, '$.rawSizeBytes'))"
            "             AS UNSIGNED)"
            " FROM operation_logs log"
            " WHERE log.action = 'VIDEO_DELETE_CLEANUP'"
            "   AND JSON_UNQUOTE(JSON_EXTRACT(log.detail_json, '$.quotaOwnerId')) = :user_id"
            "   AND NOT EXISTS (SELECT 1 FROM videos v WHERE v.object_key ="
            "       JSON_UNQUOTE(JSON_EXTRACT(log.detail_json, '$.rawObjectKey')))"
            "   AND NOT EXISTS (SELECT 1 FROM operation_logs cleaned"
            "       WHERE cleaned.action = 'OBJECT_CLEANUP_SUCCEEDED'"
            "         AND JSON_UNQUOTE(JSON_EXTRACT(cleaned.detail_json, '$.objectKey'))"
            "             = JSON_UNQUOTE(JSON_EXTRACT(log.detail_json, '$.rawObjectKey')))"
            ") retained"
        ),
        {"user_id": user_id},
    ).scalar_one()
    return int(row)


def pending_upload_reservation(
    db: Session, user_id: str, *, max_video_size_bytes: int, exclude_video_id: str | None = None
) -> int:
    """未完成 UPLOADING 视频按签名上限预占剩余额度。

    初始化只申报 sizeBytes，实际大小在 upload-complete 才校验；不预占的话并发初始化
    多份凭证可以各自按当时剩余额度封顶，叠加后突破用户配额。
    """
    statement = (
        "SELECT COALESCE(SUM(GREATEST(:max_bytes - v.size_bytes, 0)), 0)"
        " FROM videos v JOIN course_chapters ch ON ch.id = v.chapter_id"
        " JOIN courses c ON c.id = ch.course_id"
        " WHERE c.lecturer_id = :user_id AND v.status = 'UPLOADING'"
    )
    params: dict[str, object] = {"user_id": user_id, "max_bytes": max_video_size_bytes}
    if exclude_video_id is not None:
        statement += " AND v.id <> :exclude_id"
        params["exclude_id"] = exclude_video_id
    return int(db.execute(text(statement), params).scalar_one())


def quota_snapshot(db: Session, user_id: str) -> VideoQuotaSnapshot:
    return VideoQuotaSnapshot(
        quotaBytes=get_settings().max_user_storage_bytes,
        usedBytes=used_bytes(db, user_id),
    )


def ensure_capacity(db: Session, user_id: str, additional_bytes: int) -> VideoQuotaSnapshot:
    snapshot = quota_snapshot(db, user_id)
    if snapshot.usedBytes + additional_bytes > snapshot.quotaBytes:
        raise AuthError(413, "STORAGE_QUOTA_EXCEEDED", "User storage quota exceeded")
    return snapshot
