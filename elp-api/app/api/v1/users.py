"""当前用户只读会话查询接口（API 设计 §6.1、§6.3）。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.api.v1._http import request_id_of as _request_id
from app.api.v1._http import success_json as _success_json
from app.schemas.common import Envelope
from app.schemas.users import CurrentUserData
from app.services.current_user import current_user_data
from app.services.session import CurrentSession, get_current_session

router = APIRouter(tags=["users"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]


@router.get("/users/me", response_model=Envelope[CurrentUserData])
def read_current_user(
    request: Request,
    current: CurrentSessionDependency,
) -> JSONResponse:
    return _success_json(current_user_data(current), _request_id(request))
