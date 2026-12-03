"""MP4 单次 POST 上传初始化、对象确认与元数据任务入队。"""

from __future__ import annotations

import contextlib
import re
from dataclasses import dataclass
from datetime import timedelta
from typing import Any
from uuid import uuid4

import boto3
from botocore.client import ClientError
from botocore.config import Config
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import utc_now
from app.models.chapter import CourseChapter
from app.models.course import Course
from app.models.media_job import MediaJob
from app.models.video import Video
from app.schemas.curriculum import VideoData
from app.schemas.upload import (
    CompleteUploadRequest,
    InitializeUploadRequest,
    UploadCompleteData,
    UploadData,
)
from app.services.course_access import (
    CourseFacts,
    assert_editable,
    load_visible_course,
    resolve_access,
    translate_db_error,
    validation_error,
)
from app.services.idempotency import (
    recover_concurrent_claim,
    replay,
    request_fingerprint,
    require_idempotency_key,
    store,
)
from app.services.media_cleanup import write_operation_log
from app.services.session import AuthError, CurrentSession
from app.services.video_quota import ensure_capacity, pending_upload_reservation, quota_snapshot


@dataclass(frozen=True)
class UploadWriteResult:
    data: UploadData
    replayed: bool
    http_status: int = 201


def _s3_client(settings: Settings, *, public: bool) -> Any:
    return boto3.client(
        "s3",
        endpoint_url=settings.minio_public_endpoint if public else settings.minio_internal_endpoint,
        aws_access_key_id=settings.minio_access_key,
        aws_secret_access_key=settings.minio_secret_key,
        region_name=settings.minio_region,
        config=Config(signature_version="s3v4"),
    )


def _video_data(video: Video) -> VideoData:
    return VideoData(
        id=video.id,
        chapterId=video.chapter_id,
        title=video.title,
        fileName=video.file_name,
        sizeBytes=int(video.size_bytes),
        durationSec=video.duration_sec,
        width=video.width,
        height=video.height,
        status=video.status,
        enabled=video.enabled,
        sortOrder=video.sort_order,
        version=int(video.version),
        failureReason=video.failure_reason,
    )


def _safe_file_name(value: str) -> str:
    if "/" in value or "\\" in value or value in {".", ".."}:
        raise validation_error("fileName", "File name must not contain a path")
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", value).strip(".")
    if not safe:
        raise validation_error("fileName", "File name is invalid")
    return safe


def _presigned_post(
    settings: Settings, *, object_key: str, max_bytes: int
) -> tuple[str, dict[str, str], str]:
    client = _s3_client(settings, public=True)
    expires = settings.presigned_upload_expires_seconds
    result = client.generate_presigned_post(
        Bucket=settings.minio_bucket,
        Key=object_key,
        Fields={"Content-Type": "video/mp4"},
        Conditions=[
            {"Content-Type": "video/mp4"},
            ["content-length-range", 1, max_bytes],
        ],
        ExpiresIn=expires,
    )
    upload_url = str(result["url"])
    if not upload_url.startswith(settings.minio_public_endpoint):
        raise AuthError(500, "INTERNAL_ERROR", "Presigned upload endpoint is not public")
    fields = {str(key): str(value) for key, value in result["fields"].items()}
    expires_at = (utc_now() + timedelta(seconds=expires)).isoformat().replace("+00:00", "Z")
    return upload_url, fields, expires_at


def _load_editable_course(db: Session, current: CurrentSession, course_id: str) -> Course:
    access = resolve_access(current)
    course = load_visible_course(db, course_id, access, for_update=True)
    assert_editable(access, CourseFacts.from_course(course))
    return course


def _lock_quota_owner(db: Session, user_id: str) -> None:
    db.execute(text("SELECT id FROM users WHERE id = :user_id FOR UPDATE"), {"user_id": user_id})


def _chapter(db: Session, course_id: str, chapter_id: str) -> CourseChapter:
    chapter = db.scalar(
        select(CourseChapter).where(
            CourseChapter.id == chapter_id,
            CourseChapter.course_id == course_id,
            CourseChapter.enabled.is_(True),
        )
    )
    if chapter is None:
        raise AuthError(404, "NOT_FOUND", "Chapter not found")
    return chapter


def _video(db: Session, course_id: str, video_id: str) -> Video:
    video = db.scalar(
        select(Video)
        .join(CourseChapter, CourseChapter.id == Video.chapter_id)
        .where(Video.id == video_id, CourseChapter.course_id == course_id)
    )
    if video is None:
        raise AuthError(404, "NOT_FOUND", "Video not found")
    return video


def initialize_upload(
    db: Session,
    current: CurrentSession,
    course_id: str,
    payload: InitializeUploadRequest,
    idempotency_key: str | None,
    request_id: str,
    settings: Settings,
) -> UploadWriteResult:
    key = require_idempotency_key(idempotency_key)
    if payload.contentType != "video/mp4":
        raise AuthError(415, "UNSUPPORTED_MEDIA_TYPE", "Only video/mp4 is supported")
    if payload.sizeBytes > settings.max_video_size_bytes:
        raise AuthError(413, "UPLOAD_TOO_LARGE", "Video exceeds the maximum size")
    file_name = _safe_file_name(payload.fileName)
    course = _load_editable_course(db, current, course_id)
    chapter = _chapter(db, course_id, payload.chapterId)
    path = f"/management/courses/{course_id}/videos/uploads"
    fingerprint = request_fingerprint(
        {
            "chapterId": payload.chapterId,
            "title": payload.title,
            "fileName": file_name,
            "sizeBytes": payload.sizeBytes,
            "contentType": payload.contentType,
        }
    )
    replayed = replay(
        db,
        user_id=current.user.id,
        path=path,
        key=key,
        fingerprint=fingerprint,
    )
    if replayed is not None:
        return UploadWriteResult(
            data=UploadData.model_validate(replayed["data"]),
            replayed=True,
            http_status=int(replayed.get("httpStatus", 201)),
        )

    _lock_quota_owner(db, course.lecturer_id)
    quota = ensure_capacity(db, course.lecturer_id, payload.sizeBytes)
    video_id = str(uuid4())
    object_key = f"raw/{course.lecturer_id}/{video_id}/{file_name}"
    next_sort = int(
        db.execute(
            text(
                "SELECT COALESCE(MAX(sort_order) + 1, 0) FROM videos"
                " WHERE chapter_id = :chapter_id"
            ),
            {"chapter_id": chapter.id},
        ).scalar_one()
    )
    video = Video(
        id=video_id,
        chapter_id=chapter.id,
        title=payload.title,
        object_key=object_key,
        file_name=file_name,
        size_bytes=payload.sizeBytes,
        content_type="video/mp4",
        status="UPLOADING",
        enabled=True,
        sort_order=next_sort,
        version=0,
    )
    try:
        db.add(video)
        db.flush()
        snapshot = quota_snapshot(db, course.lecturer_id)
        # policy 上限取“单文件上限与可用额度中的较小值”，并扣除其它在途 UPLOADING 视频
        # 按签名上限的预占，避免申报 1 字节后各自封顶叠加突破配额。
        pending = pending_upload_reservation(
            db,
            course.lecturer_id,
            max_video_size_bytes=settings.max_video_size_bytes,
            exclude_video_id=video.id,
        )
        available = quota.quotaBytes - quota.usedBytes - pending
        if available < 1:
            raise AuthError(413, "STORAGE_QUOTA_EXCEEDED", "User storage quota exceeded")
        upload_url, fields, expires_at = _presigned_post(
            settings,
            object_key=object_key,
            max_bytes=max(min(settings.max_video_size_bytes, available), 1),
        )
        data = UploadData(
            videoId=video.id,
            uploadId=video.id,
            status=video.status,
            uploadUrl=upload_url,
            uploadMethod="POST",
            fileField="file",
            expiresAt=expires_at,
            formFields=fields,
            minSizeBytes=1,
            maxSizeBytes=settings.max_video_size_bytes,
            quotaBytes=snapshot.quotaBytes,
            usedBytes=snapshot.usedBytes,
        )
        write_operation_log(
            db,
            operator_id=current.user.id,
            action="VIDEO_UPLOAD_INIT",
            target_type="video",
            target_id=video.id,
            detail={"courseId": course_id, "chapterId": chapter.id, "objectKey": object_key},
            request_id=request_id,
        )
        store(
            db,
            user_id=current.user.id,
            path=path,
            key=key,
            fingerprint=fingerprint,
            response_snapshot={"data": data.model_dump(mode="json"), "httpStatus": 201},
        )
        db.commit()
    except DBAPIError as exc:
        if not _is_idempotency_conflict(exc):
            db.rollback()
            mapped = translate_db_error(exc)
            if mapped is not None:
                raise mapped from exc
            raise
        recovered = recover_concurrent_claim(
            db,
            exc,
            user_id=current.user.id,
            path=path,
            key=key,
            fingerprint=fingerprint,
        )
        return UploadWriteResult(
            data=UploadData.model_validate(recovered["data"]),
            replayed=True,
            http_status=int(recovered.get("httpStatus", 201)),
        )
    return UploadWriteResult(data=data, replayed=False, http_status=201)


def _is_idempotency_conflict(exc: DBAPIError) -> bool:
    original = getattr(exc, "orig", exc)
    args = tuple(getattr(original, "args", ()) or ())
    return bool(args and args[0] == 1062 and "uk_idempotency_scope" in str(original))


def _head_object(settings: Settings, video: Video) -> tuple[str, int]:
    client = _s3_client(settings, public=False)
    try:
        response = client.head_object(Bucket=settings.minio_bucket, Key=video.object_key)
    except ClientError as exc:
        code = str(exc.response.get("Error", {}).get("Code", ""))
        if code in {"404", "NoSuchKey", "NotFound"}:
            raise AuthError(404, "NOT_FOUND", "Uploaded object not found") from exc
        raise
    return str(response.get("ContentType", "")), int(response["ContentLength"])


def _validate_mp4_header(settings: Settings, video: Video) -> None:
    client = _s3_client(settings, public=False)
    response = client.get_object(
        Bucket=settings.minio_bucket,
        Key=video.object_key,
        Range="bytes 0-11",
    )
    body = response["Body"]
    try:
        header = body.read(12)
    finally:
        body.close()
    if len(header) < 12 or header[4:8] != b"ftyp":
        raise AuthError(422, "VIDEO_METADATA_INVALID", "Uploaded file is not a valid MP4")


def _copy_to_final_key(settings: Settings, video: Video, final_key: str) -> None:
    """把 upload 键对象服务端拷贝到终态键（D-045 #1）。

    浏览器持有的 presigned POST 表单在有效期内可对同一 upload 键重复 POST；
    complete 时服务端把对象拷贝到仅服务端可签名的终态键并改写 object_key，
    使表单重放无法覆盖已确认（乃至已审核发布）的视频字节。
    """
    client = _s3_client(settings, public=False)
    client.copy_object(
        Bucket=settings.minio_bucket,
        CopySource={"Bucket": settings.minio_bucket, "Key": video.object_key},
        Key=final_key,
    )


def _delete_upload_key(settings: Settings, upload_key: str) -> None:
    client = _s3_client(settings, public=False)
    client.delete_object(Bucket=settings.minio_bucket, Key=upload_key)


def complete_upload(
    db: Session,
    current: CurrentSession,
    course_id: str,
    video_id: str,
    payload: CompleteUploadRequest,
    request_id: str,
    settings: Settings,
) -> UploadCompleteData:
    course = _load_editable_course(db, current, course_id)
    video = _video(db, course_id, video_id)
    if payload.uploadId != video.id:
        raise AuthError(404, "NOT_FOUND", "Upload not found")
    if video.status != "UPLOADING":
        snapshot = quota_snapshot(db, course.lecturer_id)
        return UploadCompleteData(
            video=_video_data(video),
            status=video.status,
            quotaBytes=snapshot.quotaBytes,
            usedBytes=snapshot.usedBytes,
        )

    upload_key = str(video.object_key)
    content_type, actual_size = _head_object(settings, video)
    if content_type != "video/mp4":
        raise AuthError(415, "UNSUPPORTED_MEDIA_TYPE", "Uploaded object is not video/mp4")
    if actual_size < 1:
        raise AuthError(413, "UPLOAD_TOO_SMALL", "Uploaded object is too small")
    if actual_size > settings.max_video_size_bytes:
        raise AuthError(413, "UPLOAD_TOO_LARGE", "Uploaded object is too large")
    if actual_size > int(video.size_bytes):
        _lock_quota_owner(db, course.lecturer_id)
        ensure_capacity(db, course.lecturer_id, actual_size - int(video.size_bytes))
    _validate_mp4_header(settings, video)

    final_key = f"raw/{course.lecturer_id}/{video.id}/media.mp4"
    _copy_to_final_key(settings, video, final_key)

    # 锁序统一为 C→job→V（与 cleanup_video/schedule_refresh_jobs 一致）：
    # 先入队元数据任务，再更新视频行，避免与删除清理路径互相等待成环（D-045 #3）。
    next_version = int(video.version) + 1
    try:
        existing = db.scalar(
            select(MediaJob.id).where(
                MediaJob.video_id == video.id,
                MediaJob.type == "VIDEO_METADATA",
                MediaJob.content_version == next_version,
            )
        )
        if existing is None:
            db.add(
                MediaJob(
                    type="VIDEO_METADATA",
                    course_id=None,
                    video_id=video.id,
                    resource_id=video.id,
                    content_version=next_version,
                    status="PENDING",
                )
            )
        updated = db.execute(
            text(
                "UPDATE videos SET object_key = :final_key, size_bytes = :size,"
                " status = 'PROCESSING', failure_reason = NULL, version = version + 1"
                " WHERE id = :video_id AND status = 'UPLOADING'"
            ),
            {
                "final_key": final_key,
                "size": actual_size,
                "video_id": video.id,
            },
        )
        if getattr(updated, "rowcount", 0) != 1:
            db.rollback()
            raise AuthError(409, "VERSION_CONFLICT", "Video upload state has changed")
        write_operation_log(
            db,
            operator_id=current.user.id,
            action="VIDEO_UPLOAD_COMPLETE",
            target_type="video",
            target_id=video.id,
            detail={"courseId": course_id, "sizeBytes": actual_size},
            request_id=request_id,
        )
        snapshot = quota_snapshot(db, course.lecturer_id)
        db.commit()
    except DBAPIError as exc:
        db.rollback()
        mapped = translate_db_error(exc)
        if mapped is not None:
            raise mapped from exc
        raise
    # 提交后清理 upload 键；失败仅留孤儿对象，由日清任务按未登记超时规则回收。
    with contextlib.suppress(ClientError):
        _delete_upload_key(settings, upload_key)
    db.refresh(video)
    return UploadCompleteData(
        video=_video_data(video),
        status=video.status,
        quotaBytes=snapshot.quotaBytes,
        usedBytes=snapshot.usedBytes,
    )
