"""管理员课程审核决策与上下架接口。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import JSONResponse

from app.core import security
from app.core.responses import success_response
from app.schemas.common import Envelope
from app.schemas.course import CourseDetailData
from app.schemas.course_audit import CourseAuditDecisionRequest, CourseStatusRequest
from app.services.course_audit import change_course_status, decide_course_audit
from app.services.session import CurrentSession, DatabaseDependency, get_current_session

router = APIRouter(tags=["admin"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]
IdempotencyKeyHeader = Annotated[str | None, Header(alias="Idempotency-Key")]


def _success(request: Request, data: CourseDetailData) -> JSONResponse:
    request_id = str(getattr(request.state, "request_id", "") or security.random_token())
    return JSONResponse(
        content=success_response(data, request_id).model_dump(mode="json"),
        headers={"Cache-Control": "no-store"},
    )


@router.post(
    "/admin/courses/{courseId}/audit/decision",
    response_model=Envelope[CourseDetailData],
)
def decide_course_review(
    request: Request,
    courseId: str,  # noqa: N803
    payload: CourseAuditDecisionRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    request_id = str(getattr(request.state, "request_id", "") or security.random_token())
    data = decide_course_audit(db, current, courseId, payload, idempotency_key, request_id)
    return _success(request, data)


@router.patch(
    "/admin/courses/{courseId}/status",
    response_model=Envelope[CourseDetailData],
)
def update_course_status(
    request: Request,
    courseId: str,  # noqa: N803
    payload: CourseStatusRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    request_id = str(getattr(request.state, "request_id", "") or security.random_token())
    data = change_course_status(db, current, courseId, payload, idempotency_key, request_id)
    return _success(request, data)
