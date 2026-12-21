"""当前会话用户信息接口（仅保留只读 GET /users/me，严格对齐任务书 1210 范围）。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.core import security
from app.core.responses import success_response
from app.schemas.common import Envelope
from app.schemas.users import CurrentUserData
from app.services.profile import current_user_data
from app.services.session import CurrentSession, get_current_session

router = APIRouter(tags=["users"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "") or security.random_token())


def _success_json[T](data: T, request_id: str) -> JSONResponse:
    return JSONResponse(
        content=success_response(data, request_id).model_dump(mode="json"),
        headers={"Cache-Control": "no-store"},
    )


@router.get("/users/me", response_model=Envelope[CurrentUserData])
def read_current_user(
    request: Request,
    current: CurrentSessionDependency,
) -> JSONResponse:
    return _success_json(current_user_data(current), _request_id(request))
