"""课程统计列表、单课程统计与学员明细接口。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.core import security
from app.core.responses import success_response
from app.schemas.common import Envelope
from app.schemas.course_statistics import (
    CourseStatisticsDetailData,
    CourseStatisticsListData,
    CourseStatisticsQuery,
    LearnerStatisticsListData,
    LearnerStatisticsQuery,
)
from app.schemas.statistics import StatisticsQuery
from app.services.session import CurrentSession, DatabaseDependency, get_current_session
from app.services.statistics.courses import (
    get_course_statistics,
    list_course_learners,
    list_course_statistics,
)

router = APIRouter(tags=["statistics"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]
CourseStatisticsListQuery = Annotated[CourseStatisticsQuery, Query()]
LearnerListQuery = Annotated[LearnerStatisticsQuery, Query()]
DetailQuery = Annotated[StatisticsQuery, Query()]


def _success[T](request: Request, data: T) -> JSONResponse:
    request_id = str(getattr(request.state, "request_id", "") or security.random_token())
    return JSONResponse(
        content=success_response(data, request_id).model_dump(mode="json"),
        headers={"Cache-Control": "no-store"},
    )


@router.get(
    "/management/statistics/courses",
    response_model=Envelope[CourseStatisticsListData],
)
def read_course_statistics(
    request: Request,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    query: CourseStatisticsListQuery,
) -> JSONResponse:
    return _success(request, list_course_statistics(db, current, query))


@router.get(
    "/management/statistics/courses/{courseId}",
    response_model=Envelope[CourseStatisticsDetailData],
)
def read_course_statistics_detail(
    request: Request,
    courseId: str,  # noqa: N803
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    query: DetailQuery,
) -> JSONResponse:
    return _success(request, get_course_statistics(db, current, courseId, query))


@router.get(
    "/management/statistics/courses/{courseId}/learners",
    response_model=Envelope[LearnerStatisticsListData],
)
def read_course_learners(
    request: Request,
    courseId: str,  # noqa: N803
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    query: LearnerListQuery,
) -> JSONResponse:
    return _success(request, list_course_learners(db, current, courseId, query))
