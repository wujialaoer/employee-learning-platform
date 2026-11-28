"""课程提交审核接口。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse

from app.core import security
from app.core.responses import success_response
from app.schemas.common import Envelope
from app.schemas.course import CourseDetailData, CourseListData, CourseListQuery, CoursePreviewData
from app.schemas.course_audit import SubmitCourseRequest
from app.services.course_audit import (
    get_course_audit_detail,
    list_course_audits,
    submit_course,
)
from app.services.session import CurrentSession, DatabaseDependency, get_current_session

router = APIRouter(tags=["management"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]
IdempotencyKeyHeader = Annotated[str | None, Header(alias="Idempotency-Key")]
CourseAuditListQuery = Annotated[CourseListQuery, Query()]


def _success[T](data: T, request_id: str) -> JSONResponse:
    return JSONResponse(
        content=success_response(data, request_id).model_dump(mode="json"),
        headers={"Cache-Control": "no-store"},
    )


@router.get("/admin/course-audits", response_model=Envelope[CourseListData])
def list_course_audits_endpoint(
    request: Request,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    query: CourseAuditListQuery,
) -> JSONResponse:
    request_id = str(getattr(request.state, "request_id", "") or security.random_token())
    return _success(list_course_audits(db, current, query), request_id)


@router.get(
    "/admin/courses/{courseId}/audit",
    response_model=Envelope[CoursePreviewData],
)
def read_course_audit_detail(
    request: Request,
    courseId: str,  # noqa: N803
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    request_id = str(getattr(request.state, "request_id", "") or security.random_token())
    return _success(get_course_audit_detail(db, current, courseId), request_id)


@router.post(
    "/management/courses/{courseId}/submit",
    response_model=Envelope[CourseDetailData],
)
def submit_course_for_review(
    request: Request,
    courseId: str,  # noqa: N803
    payload: SubmitCourseRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    request_id = str(getattr(request.state, "request_id", "") or security.random_token())
    data = submit_course(db, current, courseId, payload, idempotency_key, request_id)
    return JSONResponse(
        content=success_response(data, request_id).model_dump(mode="json"),
        headers={"Cache-Control": "no-store"},
    )
