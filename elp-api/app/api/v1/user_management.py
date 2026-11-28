"""P1-05 用户与账号管理接口（API 设计 §15）。

认证、CSRF 与强制改密限制复用 ``get_current_session``；``user:manage`` 授权、乐观锁、
并发管理员保护、会话撤销和幂等由 ``app.services.user_management`` 负责。本模块不提供删除
接口，所有响应均为 ``Cache-Control: no-store``。
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse

from app.core import security
from app.core.responses import success_response
from app.schemas.common import Envelope
from app.schemas.user_management import (
    AssignRolesRequest,
    CreateUserRequest,
    ManagedUserData,
    ManagedUserDetailData,
    ManagedUserListData,
    ManagedUserListQuery,
    OperationLogListData,
    OperationLogQuery,
    PasswordResetData,
    ResetUserPasswordRequest,
    RoleListData,
    UpdateManagedUserRequest,
    UpdateUserStatusRequest,
)
from app.services import user_management as service
from app.services.session import (
    CurrentSession,
    DatabaseDependency,
    get_current_session,
)

router = APIRouter(tags=["user-management"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]
ListQueryDependency = Annotated[ManagedUserListQuery, Query()]
OperationLogQueryDependency = Annotated[OperationLogQuery, Query()]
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


@router.get("/roles", response_model=Envelope[RoleListData])
def read_roles(
    request: Request,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    return _success_json(service.list_roles(db, current), _request_id(request))


@router.get("/admin/users", response_model=Envelope[ManagedUserListData])
def read_users(
    request: Request,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    query: ListQueryDependency,
) -> JSONResponse:
    return _success_json(service.list_users(db, current, query), _request_id(request))


@router.get("/admin/users/{userId}", response_model=Envelope[ManagedUserDetailData])
def read_user(
    request: Request,
    userId: str,  # noqa: N803 - API contract uses camelCase path parameters
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    return _success_json(service.get_user(db, current, userId), _request_id(request))


@router.post("/admin/users", response_model=Envelope[ManagedUserData], status_code=201)
def create_user(
    request: Request,
    payload: CreateUserRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    data = service.create_user(db, current, payload, _request_id(request))
    return _success_json(data, _request_id(request), status_code=201)


@router.patch("/admin/users/{userId}", response_model=Envelope[ManagedUserData])
def update_user(
    request: Request,
    userId: str,  # noqa: N803 - API contract uses camelCase path parameters
    payload: UpdateManagedUserRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    data = service.update_user(db, current, userId, payload, _request_id(request))
    return _success_json(data, _request_id(request))


@router.put("/admin/users/{userId}/roles", response_model=Envelope[ManagedUserData])
def assign_roles(
    request: Request,
    userId: str,  # noqa: N803 - API contract uses camelCase path parameters
    payload: AssignRolesRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    data = service.assign_roles(db, current, userId, payload, _request_id(request))
    return _success_json(data, _request_id(request))


@router.patch("/admin/users/{userId}/status", response_model=Envelope[ManagedUserData])
def update_user_status(
    request: Request,
    userId: str,  # noqa: N803 - API contract uses camelCase path parameters
    payload: UpdateUserStatusRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    data = service.update_user_status(db, current, userId, payload, _request_id(request))
    return _success_json(data, _request_id(request))


@router.post(
    "/admin/users/{userId}/password-reset",
    response_model=Envelope[PasswordResetData],
)
def reset_user_password(
    request: Request,
    userId: str,  # noqa: N803 - API contract uses camelCase path parameters
    payload: ResetUserPasswordRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    data = service.reset_user_password(
        db,
        current,
        userId,
        payload,
        idempotency_key,
        _request_id(request),
    )
    return _success_json(data, _request_id(request))


@router.get(
    "/admin/users/{userId}/operation-logs",
    response_model=Envelope[OperationLogListData],
)
def read_operation_logs(
    request: Request,
    userId: str,  # noqa: N803 - API contract uses camelCase path parameters
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    query: OperationLogQueryDependency,
) -> JSONResponse:
    data = service.list_operation_logs(db, current, userId, query)
    return _success_json(data, _request_id(request))
