"""章节与视频管理接口（API 设计 §9.7～§9.9）。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.api.v1._http import request_id_of as _request_id
from app.api.v1._http import success_json as _success_json
from app.schemas.common import Envelope
from app.schemas.curriculum import (
    ChapterMutationData,
    CreateChapterRequest,
    CurriculumDeleteData,
    UpdateChapterRequest,
    UpdateVideoRequest,
    VideoData,
    VideoMutationData,
)
from app.services.curriculum import CurriculumService
from app.services.session import CurrentSession, DatabaseDependency, get_current_session

router = APIRouter(tags=["curriculum"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]


@router.post(
    "/management/courses/{courseId}/chapters",
    response_model=Envelope[ChapterMutationData],
    status_code=201,
)
def create_chapter(
    request: Request,
    courseId: str,  # noqa: N803
    payload: CreateChapterRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    data = CurriculumService(db).create_chapter(current, courseId, payload, _request_id(request))
    return _success_json(data, _request_id(request), status_code=201)


@router.patch(
    "/management/courses/{courseId}/chapters/{chapterId}",
    response_model=Envelope[ChapterMutationData],
)
def update_chapter(
    request: Request,
    courseId: str,  # noqa: N803
    chapterId: str,  # noqa: N803
    payload: UpdateChapterRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    data = CurriculumService(db).update_chapter(
        current, courseId, chapterId, payload, _request_id(request)
    )
    return _success_json(data, _request_id(request))


@router.delete(
    "/management/courses/{courseId}/chapters/{chapterId}",
    response_model=Envelope[CurriculumDeleteData],
)
def delete_chapter(
    request: Request,
    courseId: str,  # noqa: N803
    chapterId: str,  # noqa: N803
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    data = CurriculumService(db).delete_chapter(current, courseId, chapterId, _request_id(request))
    return _success_json(data, _request_id(request))


@router.get(
    "/management/courses/{courseId}/videos/{videoId}",
    response_model=Envelope[VideoData],
)
def read_video(
    request: Request,
    courseId: str,  # noqa: N803
    videoId: str,  # noqa: N803
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    data = CurriculumService(db).get_video(current, courseId, videoId)
    return _success_json(data, _request_id(request))


@router.patch(
    "/management/courses/{courseId}/videos/{videoId}",
    response_model=Envelope[VideoMutationData],
)
def update_video(
    request: Request,
    courseId: str,  # noqa: N803
    videoId: str,  # noqa: N803
    payload: UpdateVideoRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    data = CurriculumService(db).update_video(
        current, courseId, videoId, payload, _request_id(request)
    )
    return _success_json(data, _request_id(request))


@router.delete(
    "/management/courses/{courseId}/videos/{videoId}",
    response_model=Envelope[CurriculumDeleteData],
)
def delete_video(
    request: Request,
    courseId: str,  # noqa: N803
    videoId: str,  # noqa: N803
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    data = CurriculumService(db).delete_video(current, courseId, videoId, _request_id(request))
    return _success_json(data, _request_id(request))
