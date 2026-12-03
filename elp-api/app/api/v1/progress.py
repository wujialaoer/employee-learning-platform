"""视频进度查询与保存接口。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.core import security
from app.core.responses import success_response
from app.schemas.common import Envelope
from app.schemas.progress import SaveVideoProgressRequest, VideoProgressData, VideoProgressSaveData
from app.services.course_progress import get_video_progress, save_video_progress
from app.services.session import (
    CurrentSession,
    DatabaseDependency,
    SettingsDependency,
    get_current_session,
)

router = APIRouter(tags=["learning-progress"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]


def _success[T](request: Request, data: T) -> JSONResponse:
    request_id = str(getattr(request.state, "request_id", "") or security.random_token())
    return JSONResponse(
        content=success_response(data, request_id).model_dump(mode="json"),
        headers={"Cache-Control": "no-store"},
    )


@router.get(
    "/courses/{courseId}/videos/{videoId}/progress",
    response_model=Envelope[VideoProgressData],
)
def read_video_progress(
    request: Request,
    courseId: str,  # noqa: N803
    videoId: str,  # noqa: N803
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    return _success(request, get_video_progress(db, current, courseId, videoId))


@router.put(
    "/courses/{courseId}/videos/{videoId}/progress",
    response_model=Envelope[VideoProgressSaveData],
)
def write_video_progress(
    request: Request,
    courseId: str,  # noqa: N803
    videoId: str,  # noqa: N803
    payload: SaveVideoProgressRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    settings: SettingsDependency,
) -> JSONResponse:
    data = save_video_progress(
        db,
        current,
        courseId,
        videoId,
        payload,
        settings,
        str(getattr(request.state, "request_id", "") or security.random_token()),
    )
    return _success(request, data)
