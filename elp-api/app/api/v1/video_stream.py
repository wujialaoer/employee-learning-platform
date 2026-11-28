"""学员视频流与讲师/管理员预览流接口。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import JSONResponse, StreamingResponse

from app.core import security
from app.core.responses import error_response
from app.services.session import (
    CurrentSession,
    DatabaseDependency,
    SettingsDependency,
    get_current_session,
)
from app.services.video_access import learning_video, preview_video
from app.services.video_stream import RangeNotSatisfiable, open_video_stream

router = APIRouter(tags=["video-stream"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]
RangeHeader = Annotated[str | None, Header(alias="Range")]
IfRangeHeader = Annotated[str | None, Header(alias="If-Range")]


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "") or security.random_token())


def _range_error(request_id: str, total_size: int) -> JSONResponse:
    payload = error_response("RANGE_NOT_SATISFIABLE", "Range not satisfiable", request_id)
    return JSONResponse(
        content=payload.model_dump(mode="json"),
        status_code=416,
        headers={
            "Content-Range": f"bytes */{total_size}",
            "Cache-Control": "private, no-cache",
        },
    )


@router.get("/courses/{courseId}/videos/{videoId}/stream", response_model=None)
def stream_learning_video(
    request: Request,
    courseId: str,  # noqa: N803
    videoId: str,  # noqa: N803
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    settings: SettingsDependency,
    range_header: RangeHeader = None,
    if_range: IfRangeHeader = None,
) -> StreamingResponse | JSONResponse:
    video = learning_video(db, current, courseId, videoId)
    try:
        stream = open_video_stream(
            settings, video, range_header=range_header, if_range=if_range
        )
    except RangeNotSatisfiable as exc:
        return _range_error(_request_id(request), exc.total_size)
    return StreamingResponse(
        stream.body,
        status_code=stream.status_code,
        headers=stream.headers,
        media_type="video/mp4",
    )


@router.get("/management/courses/{courseId}/videos/{videoId}/preview-stream", response_model=None)
def stream_preview_video(
    request: Request,
    courseId: str,  # noqa: N803
    videoId: str,  # noqa: N803
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    settings: SettingsDependency,
    range_header: RangeHeader = None,
    if_range: IfRangeHeader = None,
) -> StreamingResponse | JSONResponse:
    video = preview_video(db, current, courseId, videoId)
    try:
        stream = open_video_stream(
            settings, video, range_header=range_header, if_range=if_range
        )
    except RangeNotSatisfiable as exc:
        return _range_error(_request_id(request), exc.total_size)
    return StreamingResponse(
        stream.body,
        status_code=stream.status_code,
        headers=stream.headers,
        media_type="video/mp4",
    )
