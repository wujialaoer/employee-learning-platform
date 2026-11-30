"""讲师与管理员课程管理接口（P0-04B，API 设计 §3.2、§9.3、§9.4、§9.6、§16）。

路由层只做请求装配：认证、CSRF 与强制改密白名单复用 P0-01A 的 ``get_current_session``，
``Idempotency-Key`` 之外的授权、状态权限、乐观锁、幂等和数据库错误映射全部由
``app.services.courses`` 与 ``app.services.course_access`` 完成。

缓存按 §2.6：管理接口一律 ``Cache-Control: no-store``。所有响应包含 ``sensitivity``，
列表只用 ``completedVideoRecordCount`` / ``validVideoCount`` 表达数量，不输出完成百分比。
``POST``/``PATCH`` 需要 ``X-CSRF-Token``，由会话层逐请求校验；``POST`` 另按 §2.5
要求 ``Idempotency-Key``。
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse

from app.core import security
from app.core.responses import success_response
from app.schemas.common import Envelope
from app.schemas.course import (
    CourseDeleteData,
    CourseDetailData,
    CourseListData,
    CourseListQuery,
    CoursePreviewData,
    CreateCourseRequest,
    UpdateCourseRequest,
)
from app.services.course_access import require_create_permission, resolve_access
from app.services.courses import CourseService
from app.services.session import (
    CurrentSession,
    DatabaseDependency,
    get_current_session,
)

router = APIRouter(tags=["management"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]
ListQueryDependency = Annotated[CourseListQuery, Query()]
# 缺失键由服务层按 §16 返回 400 INVALID_REQUEST，因此这里必须允许 FastAPI 传入默认值。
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


@router.get("/management/courses", response_model=Envelope[CourseListData])
def read_courses(
    request: Request,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    query: ListQueryDependency,
) -> JSONResponse:
    """§9.3 我的课程与全部课程：讲师强制本人，``lecturerId`` 客户端值被忽略。"""
    access = resolve_access(current)
    data = CourseService(db).list_courses(access, query)
    return _success_json(data, _request_id(request))


@router.post("/management/courses", response_model=Envelope[CourseDetailData])
def create_course(
    request: Request,
    payload: CreateCourseRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    """§9.4 创建 ``DRAFT`` 课程；幂等重放返回首次结果与首次状态码。"""
    access = require_create_permission(current)
    service = CourseService(db)
    result = service.create(current, access, payload, idempotency_key, _request_id(request))
    return _success_json(result.detail, _request_id(request), status_code=result.http_status)


@router.get("/management/courses/{courseId}", response_model=Envelope[CourseDetailData])
def read_course(
    request: Request,
    courseId: str,  # noqa: N803 - API 契约路径参数使用 camelCase
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    """§9.4 课程编辑详情（只读，不写审核、学习或统计事实）。"""
    access = resolve_access(current)
    data = CourseService(db).detail(access, courseId)
    return _success_json(data, _request_id(request))


@router.patch("/management/courses/{courseId}", response_model=Envelope[CourseDetailData])
def update_course(
    request: Request,
    courseId: str,  # noqa: N803 - API 契约路径参数使用 camelCase
    payload: UpdateCourseRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    """§9.4 修改课程基本信息，携带当前 ``version``；冲突返回最新 ``version``。"""
    access = resolve_access(current)
    data = CourseService(db).update(current, access, courseId, payload, _request_id(request))
    return _success_json(data, _request_id(request))


@router.delete("/management/courses/{courseId}", response_model=Envelope[CourseDeleteData])
def delete_course(
    request: Request,
    courseId: str,  # noqa: N803 - API 契约路径参数使用 camelCase
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    """删除无业务依赖的 DRAFT 课程；其他状态返回 409。"""
    access = resolve_access(current)
    data = CourseService(db).delete_draft(current, access, courseId, _request_id(request))
    return _success_json(data, _request_id(request))


@router.get("/management/courses/{courseId}/preview", response_model=Envelope[CoursePreviewData])
def preview_course(
    request: Request,
    courseId: str,  # noqa: N803 - API 契约路径参数使用 camelCase
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    """§9.6 课程预览：只读，不创建学习会话、不写进度、不计入学习统计。"""
    access = resolve_access(current)
    data = CourseService(db).preview(access, courseId)
    return _success_json(data, _request_id(request))
