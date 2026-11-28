"""P0-04A 分类接口（API 设计 §5.2、§7）。

路由层只做请求装配：认证、CSRF、强制改密白名单复用 P0-01A 的 ``get_current_session``，
``category:manage`` 授权、乐观锁与名称唯一语义由 ``app.services.categories`` 完成。
不提供删除分类的路径。缓存头按 §2.6：管理端与所有写接口 ``no-store``；
学员端 ``GET /categories`` 返回与用户无关的启用分类，使用 ``private, no-cache``，
不使用公共缓存。响应只包含 §5.2 分类模型字段。
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.core import security
from app.core.responses import success_response
from app.schemas.category import (
    CategoryData,
    CreateCategoryRequest,
    UpdateCategoryRequest,
)
from app.schemas.common import Envelope
from app.services import categories as service
from app.services.session import (
    CurrentSession,
    DatabaseDependency,
    get_current_session,
)

router = APIRouter(tags=["categories"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]

_NO_STORE = {"Cache-Control": "no-store"}
_PRIVATE_NO_CACHE = {"Cache-Control": "private, no-cache"}


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "") or security.random_token())


def _success_json[T](data: T, request: Request, headers: dict[str, str]) -> JSONResponse:
    return JSONResponse(
        content=success_response(data, _request_id(request)).model_dump(mode="json"),
        headers=headers,
    )


@router.get("/categories", response_model=Envelope[list[CategoryData]])
def read_categories(
    request: Request,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    """Enabled categories for learner filtering and lecturer course editing (§7.1)."""
    data = service.list_categories(db, enabled_only=True)
    return _success_json(data, request, _PRIVATE_NO_CACHE)


@router.get("/admin/categories", response_model=Envelope[list[CategoryData]])
def read_admin_categories(
    request: Request,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    """All categories, including disabled ones, for administrators only."""
    service.require_category_manage(current)
    data = service.list_categories(db, enabled_only=False)
    return _success_json(data, request, _NO_STORE)


@router.post("/admin/categories", response_model=Envelope[CategoryData])
def create_category(
    request: Request,
    payload: CreateCategoryRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    """Create a category at ``version=0``; the write path is CSRF-checked by the session layer."""
    service.require_category_manage(current)
    data = service.create_category(db, payload)
    return _success_json(data, request, _NO_STORE)


@router.patch("/admin/categories/{categoryId}", response_model=Envelope[CategoryData])
def update_category(
    request: Request,
    categoryId: str,  # noqa: N803 - API JSON contract uses camelCase path parameters
    payload: UpdateCategoryRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    """Rename, reorder, enable or disable a category with an optimistic-lock ``version``."""
    service.require_category_manage(current)
    data = service.update_category(db, categoryId, payload)
    return _success_json(data, request, _NO_STORE)
