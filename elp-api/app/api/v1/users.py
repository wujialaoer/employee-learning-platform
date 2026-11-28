"""P0-03A 个人中心接口（API 设计 §6.1、§6.3）。

路由层只做请求装配：认证、CSRF 和强制改密白名单全部复用 P0-01A 的 `get_current_session`，
用户模型与版本冲突语义由 `app.services.profile` 完成。两个接口都返回 `Cache-Control: no-store`，
且调用 `GET /users/me` 不轮换 Session 与 CSRF。P1-05 用户管理子路由在这里挂载，避免修改共享
`api/v1/router.py` 与 `main.py`。
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.api.v1.user_management import router as user_management_router
from app.core import security
from app.core.responses import success_response
from app.schemas.common import Envelope
from app.schemas.users import CurrentUserData, UpdateProfileRequest, UserProfileData
from app.services.profile import ProfileService, current_user_data, profile_data
from app.services.session import (
    CurrentSession,
    DatabaseDependency,
    get_current_session,
)

router = APIRouter(tags=["users"])
router.include_router(user_management_router)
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


@router.patch("/users/me", response_model=Envelope[UserProfileData])
def update_current_user(
    request: Request,
    payload: UpdateProfileRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    user = ProfileService(db).update_display_name(current, payload)
    return _success_json(profile_data(user), _request_id(request))
