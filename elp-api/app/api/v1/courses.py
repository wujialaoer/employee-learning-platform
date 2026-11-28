"""学员课程中心与课程详情接口（API 设计 §8.4、§8.5）。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.core import security
from app.core.responses import success_response
from app.schemas.common import Envelope
from app.schemas.course_catalog import CourseDetailData, CourseListData, CourseListQuery
from app.services.course_catalog import list_course_catalog
from app.services.course_detail import get_course_detail
from app.services.session import CurrentSession, DatabaseDependency, get_current_session

router = APIRouter(tags=["courses"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]
ListQueryDependency = Annotated[CourseListQuery, Query()]
_NO_STORE = {"Cache-Control": "no-store"}


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "") or security.random_token())


def _success_json[T](data: T, request_id: str) -> JSONResponse:
    return JSONResponse(
        content=success_response(data, request_id).model_dump(mode="json"),
        headers=_NO_STORE,
    )


@router.get("/courses", response_model=Envelope[CourseListData])
def read_courses(
    request: Request,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    query: ListQueryDependency,
) -> JSONResponse:
    data = list_course_catalog(db, current, query)
    return _success_json(data, _request_id(request))


@router.get("/courses/{courseId}", response_model=Envelope[CourseDetailData])
def read_course(
    request: Request,
    courseId: str,  # noqa: N803
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    data = get_course_detail(db, current, courseId)
    return _success_json(data, _request_id(request))
