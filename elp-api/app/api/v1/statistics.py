"""讲师与管理员学习统计概况接口（严格按任务书 1210 移除趋势接口）。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.core import security
from app.core.responses import success_response
from app.schemas.common import Envelope
from app.schemas.statistics import StatisticsOverviewData, StatisticsQuery
from app.services.session import CurrentSession, DatabaseDependency, get_current_session
from app.services.statistics.dashboards import statistics_overview

router = APIRouter(tags=["statistics"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]
OverviewQuery = Annotated[StatisticsQuery, Query()]


def _success[T](request: Request, data: T) -> JSONResponse:
    request_id = str(getattr(request.state, "request_id", "") or security.random_token())
    return JSONResponse(
        content=success_response(data, request_id).model_dump(mode="json"),
        headers={"Cache-Control": "no-store"},
    )


@router.get(
    "/management/statistics/overview",
    response_model=Envelope[StatisticsOverviewData],
)
def read_statistics_overview(
    request: Request,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    query: OverviewQuery,
) -> JSONResponse:
    return _success(request, statistics_overview(db, current, query))
