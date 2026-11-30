"""课程封面占位图、版本化鉴权读取与异步刷新接口。"""

from __future__ import annotations

from typing import Annotated, Any
from uuid import uuid4

import boto3
from botocore.client import ClientError
from botocore.config import Config
from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core import security
from app.core.config import Settings
from app.core.responses import success_response
from app.schemas.common import Envelope
from app.services.course_access import load_visible_course, resolve_access
from app.services.cover_tokens import CoverToken, verify_cover_token
from app.services.idempotency import (
    recover_concurrent_claim,
    replay,
    request_fingerprint,
    require_idempotency_key,
    store,
)
from app.services.media_cleanup import write_operation_log
from app.services.permissions import permissions_for_roles
from app.services.session import (
    AuthError,
    CurrentSession,
    DatabaseDependency,
    SettingsDependency,
    get_current_session,
)

router = APIRouter(tags=["course-covers"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]
IdempotencyKeyHeader = Annotated[str | None, Header(alias="Idempotency-Key")]
IfNoneMatchHeader = Annotated[str | None, Header(alias="If-None-Match")]
_PLACEHOLDER = (
    b'<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720">'
    b'<rect width="100%" height="100%" fill="#e5e7eb"/>'
    b'<text x="50%" y="50%" text-anchor="middle" dominant-baseline="middle"'
    b' fill="#6b7280" font-size="48">Course Cover</text></svg>'
)


class CoverRefreshData(BaseModel):
    jobId: str
    status: str


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "") or security.random_token())


def _json[T](data: T, request_id: str, status_code: int = 200) -> JSONResponse:
    return JSONResponse(
        content=success_response(data, request_id).model_dump(mode="json"),
        status_code=status_code,
        headers={"Cache-Control": "no-store"},
    )


def _s3(settings: Settings) -> Any:
    return boto3.client(
        "s3",
        endpoint_url=settings.minio_internal_endpoint,
        aws_access_key_id=settings.minio_access_key,
        aws_secret_access_key=settings.minio_secret_key,
        region_name=settings.minio_region,
        config=Config(signature_version="s3v4"),
    )


def _can_read(current: CurrentSession, *, lecturer_id: str, status: str) -> bool:
    permissions = permissions_for_roles(role.code for role in current.user.roles)
    if "course:manage:all" in permissions or lecturer_id == current.user.id:
        return True
    return status == "PUBLISHED" and "course:learn" in permissions


@router.get("/files/course-covers/placeholder", response_model=None)
def read_placeholder(request: Request, current: CurrentSessionDependency) -> Response:
    return Response(
        content=_PLACEHOLDER,
        media_type="image/svg+xml",
        headers={
            "ETag": '"course-cover-placeholder-v1"',
            "Cache-Control": "private, max-age=3600",
        },
    )


@router.get("/files/course-covers/{coverId}", response_model=None)
def read_cover(
    request: Request,
    coverId: str,  # noqa: N803
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    settings: SettingsDependency,
    if_none_match: IfNoneMatchHeader = None,
) -> Response:
    token = verify_cover_token(coverId, security.auth_key(settings.auth_signing_secret))
    if token is None:
        raise AuthError(404, "COVER_NOT_FOUND", "Course cover not found")
    return _read_cover_response(db, current, settings, token, if_none_match)


def _read_cover_response(
    db: Session,
    current: CurrentSession,
    settings: Settings,
    token: CoverToken,
    if_none_match: str | None,
) -> Response:
    course = (
        db.execute(
            text(
                "SELECT id, lecturer_id, status, cover_status, cover_object_key,"
                " source_video_id, version FROM courses WHERE id = :course_id"
            ),
            {"course_id": token.course_id},
        )
        .mappings()
        .first()
    )
    if course is None or not _can_read(
        current,
        lecturer_id=str(course["lecturer_id"]),
        status=str(course["status"]),
    ):
        raise AuthError(404, "COVER_NOT_FOUND", "Course cover not found")
    current_key = course["cover_object_key"]
    if (
        course["cover_status"] != "READY"
        or current_key != token.object_key
        or course["source_video_id"] != token.source_video_id
        or int(course["version"]) != token.course_version
    ):
        raise AuthError(410, "COVER_GONE", "Course cover has been replaced")
    etag_source = ""
    s3 = _s3(settings)
    try:
        head = s3.head_object(Bucket=settings.minio_bucket, Key=token.object_key)
        etag_source = str(head.get("ETag", "")).strip('"')
    except ClientError as exc:
        raise AuthError(404, "COVER_NOT_FOUND", "Course cover not found") from exc
    etag = f'"cover-{token.course_id}-{token.course_version}-{etag_source}"'
    headers = {
        "ETag": etag,
        "Cache-Control": "private, max-age=300, must-revalidate",
    }
    if if_none_match == etag:
        return Response(status_code=304, headers=headers)
    try:
        response = s3.get_object(Bucket=settings.minio_bucket, Key=token.object_key)
    except ClientError as exc:
        raise AuthError(404, "COVER_NOT_FOUND", "Course cover not found") from exc
    return Response(
        content=response["Body"].read(),
        media_type="image/jpeg",
        headers=headers,
    )


@router.post(
    "/management/courses/{courseId}/cover/refresh",
    response_model=Envelope[CoverRefreshData],
    status_code=202,
)
def refresh_cover(
    request: Request,
    courseId: str,  # noqa: N803
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    key = require_idempotency_key(idempotency_key)
    access = resolve_access(current)
    # 先锁课程行再做幂等重放，与其他幂等路径一致，避免并发同键重放窗口返回 409。
    course = load_visible_course(db, courseId, access, for_update=True)
    first = db.execute(
        text(
            "SELECT v.id FROM videos v JOIN course_chapters ch ON ch.id = v.chapter_id"
            " WHERE ch.course_id = :course_id AND ch.enabled = 1 AND v.enabled = 1"
            "   AND v.status = 'READY' ORDER BY ch.sort_order, v.sort_order, v.id LIMIT 1"
        ),
        {"course_id": courseId},
    ).scalar_one_or_none()
    if first is None:
        raise AuthError(422, "COURSE_NOT_READY", "Course has no valid video")
    path = f"/management/courses/{courseId}/cover/refresh"
    fingerprint = request_fingerprint(
        {"courseId": courseId, "videoId": str(first), "version": int(course.version)}
    )
    replayed = replay(db, user_id=current.user.id, path=path, key=key, fingerprint=fingerprint)
    if replayed is not None:
        return _json(CoverRefreshData.model_validate(replayed["data"]), _request_id(request), 202)

    # 只复用仍可执行/执行中的任务；FAILED/CANCELLED/SUCCEEDED 都是终态，
    # 刷新必须创建新任务，并返回所选任务的真实状态。
    job = (
        db.execute(
            text(
                "SELECT id, status FROM media_jobs WHERE course_id = :course_id"
                " AND type = 'COVER_EXTRACT' AND content_version = :version"
                " AND status IN ('PENDING', 'RUNNING', 'RETRY_WAIT')"
                " ORDER BY created_at DESC LIMIT 1"
            ),
            {"course_id": courseId, "version": int(course.version)},
        )
        .mappings()
        .first()
    )
    try:
        if job is None:
            job_id = str(uuid4())
            db.execute(
                text(
                    "INSERT INTO media_jobs"
                    " (id, type, course_id, video_id, resource_id, content_version, status,"
                    "  created_at, updated_at)"
                    " SELECT :id, 'COVER_EXTRACT', :course_id, :video_id, :course_id,"
                    " :version, 'PENDING', UTC_TIMESTAMP(6), UTC_TIMESTAMP(6)"
                    " WHERE NOT EXISTS (SELECT 1 FROM media_jobs WHERE course_id = :course_id"
                    "                   AND type = 'COVER_EXTRACT' AND content_version = :version"
                    "                   AND status IN ('PENDING', 'RUNNING', 'RETRY_WAIT'))"
                ),
                {
                    "id": job_id,
                    "course_id": courseId,
                    "video_id": str(first),
                    "version": int(course.version),
                },
            )
            job = (
                db.execute(text("SELECT id, status FROM media_jobs WHERE id = :id"), {"id": job_id})
                .mappings()
                .first()
            )
        if job is None:
            raise RuntimeError("Cover job was not created")
        data = CoverRefreshData(jobId=str(job["id"]), status=str(job["status"]))
        write_operation_log(
            db,
            operator_id=current.user.id,
            action="COVER_REFRESH",
            target_type="course",
            target_id=courseId,
            detail={"jobId": str(job["id"]), "videoId": str(first)},
            request_id=_request_id(request),
        )
        store(
            db,
            user_id=current.user.id,
            path=path,
            key=key,
            fingerprint=fingerprint,
            response_snapshot={"data": data.model_dump(mode="json"), "httpStatus": 202},
        )
        db.commit()
    except DBAPIError as exc:
        recovered = recover_concurrent_claim(
            db, exc, user_id=current.user.id, path=path, key=key, fingerprint=fingerprint
        )
        return _json(CoverRefreshData.model_validate(recovered["data"]), _request_id(request), 202)
    return _json(data, _request_id(request), 202)
