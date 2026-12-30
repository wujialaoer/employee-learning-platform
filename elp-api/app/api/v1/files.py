"""课程封面占位图、版本化鉴权读取与异步刷新路由（薄适配层）。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import JSONResponse, Response

from app.api.v1._http import request_id_of as _request_id
from app.api.v1._http import success_json as _json
from app.schemas.common import Envelope
from app.services.course_covers import (
    PLACEHOLDER_CACHE_CONTROL,
    PLACEHOLDER_ETAG,
    PLACEHOLDER_SVG,
    CoverRefreshData,
    read_cover_asset,
    refresh_course_cover,
)
from app.services.session import (
    CurrentSession,
    DatabaseDependency,
    SettingsDependency,
    get_current_session,
)

router = APIRouter(tags=["course-covers"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]
IdempotencyKeyHeader = Annotated[str | None, Header(alias="Idempotency-Key")]
IfNoneMatchHeader = Annotated[str | None, Header(alias="If-None-Match")]


@router.get("/files/course-covers/placeholder", response_model=None)
def read_placeholder(request: Request, current: CurrentSessionDependency) -> Response:
    return Response(
        content=PLACEHOLDER_SVG,
        media_type="image/svg+xml",
        headers={
            "ETag": PLACEHOLDER_ETAG,
            "Cache-Control": PLACEHOLDER_CACHE_CONTROL,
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
    asset = read_cover_asset(
        db,
        current,
        settings,
        cover_id=coverId,
        if_none_match=if_none_match,
    )
    if asset.not_modified:
        return Response(status_code=304, headers=asset.headers)
    return Response(
        content=asset.content or b"",
        media_type=asset.media_type or "image/jpeg",
        headers=asset.headers,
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
    data = refresh_course_cover(
        db,
        current,
        course_id=courseId,
        idempotency_key=idempotency_key,
        request_id=_request_id(request),
    )
    return _json(data, _request_id(request), 202)
