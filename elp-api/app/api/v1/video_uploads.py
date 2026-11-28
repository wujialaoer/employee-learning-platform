"""视频上传初始化与确认接口（API 设计 §9.8）。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import JSONResponse

from app.core import security
from app.core.responses import success_response
from app.schemas.common import Envelope
from app.schemas.upload import (
    CompleteUploadRequest,
    InitializeUploadRequest,
    UploadCompleteData,
    UploadData,
)
from app.services.session import (
    CurrentSession,
    DatabaseDependency,
    SettingsDependency,
    get_current_session,
)
from app.services.uploads import complete_upload, initialize_upload

router = APIRouter(tags=["video-uploads"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]
IdempotencyKeyHeader = Annotated[str | None, Header(alias="Idempotency-Key")]
_NO_STORE = {"Cache-Control": "no-store"}


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "") or security.random_token())


def _success_json[T](data: T, request_id: str, status_code: int = 200) -> JSONResponse:
    return JSONResponse(
        content=success_response(data, request_id).model_dump(mode="json"),
        status_code=status_code,
        headers=_NO_STORE,
    )


@router.post(
    "/management/courses/{courseId}/videos/uploads",
    response_model=Envelope[UploadData],
    status_code=201,
)
def start_upload(
    request: Request,
    courseId: str,  # noqa: N803
    payload: InitializeUploadRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    settings: SettingsDependency,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    result = initialize_upload(
        db,
        current,
        courseId,
        payload,
        idempotency_key,
        _request_id(request),
        settings,
    )
    return _success_json(result.data, _request_id(request), status_code=result.http_status)


@router.post(
    "/management/courses/{courseId}/videos/{videoId}/upload-complete",
    response_model=Envelope[UploadCompleteData],
    status_code=202,
)
def finish_upload(
    request: Request,
    courseId: str,  # noqa: N803
    videoId: str,  # noqa: N803
    payload: CompleteUploadRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    settings: SettingsDependency,
) -> JSONResponse:
    data = complete_upload(
        db,
        current,
        courseId,
        videoId,
        payload,
        _request_id(request),
        settings,
    )
    return _success_json(data, _request_id(request), status_code=202)
