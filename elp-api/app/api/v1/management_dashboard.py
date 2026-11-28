"""教学工作台接口（P0-04B，API 设计 §3.1、§9.2）。

路由层只做请求装配：认证、CSRF 与强制改密白名单复用 P0-01A 的 ``get_current_session``，
``course:manage:own`` 解析与本人课程聚合由 ``app.services.courses`` 完成。
纯管理员没有 ``course:manage:own``，本接口返回 ``403 FORBIDDEN``：平台工作台
``GET /admin/dashboard`` 属于 P0-18A，不在本卡实现。响应按 §2.6 使用 ``no-store``，
只输出数量字段（``completedVideoRecordCount`` / ``validVideoCount``），不输出完成百分比。
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.core import security
from app.core.responses import success_response
from app.schemas.common import Envelope
from app.schemas.course import LecturerDashboardData
from app.services.course_access import require_dashboard_access
from app.services.courses import CourseService
from app.services.session import (
    CurrentSession,
    DatabaseDependency,
    get_current_session,
)

router = APIRouter(tags=["management"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]

_NO_STORE = {"Cache-Control": "no-store"}


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "") or security.random_token())


def _success_json[T](data: T, request_id: str) -> JSONResponse:
    return JSONResponse(
        content=success_response(data, request_id).model_dump(mode="json"),
        headers=_NO_STORE,
    )


@router.get("/management/dashboard", response_model=Envelope[LecturerDashboardData])
def read_lecturer_dashboard(
    request: Request,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    """§9.2 教学工作台：当前讲师本人课程统计与最近课程。"""
    access = require_dashboard_access(current)
    data = CourseService(db).dashboard(access)
    return _success_json(data, _request_id(request))
