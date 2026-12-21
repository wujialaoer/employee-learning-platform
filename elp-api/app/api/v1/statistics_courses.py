"""课程统计列表接口（严格按任务书 1210 移除单课程明细与学员明细接口）。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.core import security
from app.core.responses import success_response
from app.schemas.common import Envelope
from app.schemas.course_statistics import (
    CourseStatisticsListData,
    CourseStatisticsQuery,
)
from app.services.session import CurrentSession, DatabaseDependency, get_current_session
from app.services.statistics.courses import list_course_statistics

router = APIRouter(tags=["statistics"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]
CourseStatisticsListQuery = Annotated[CourseStatisticsQuery, Query()]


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
