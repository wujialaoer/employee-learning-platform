"""单学员跨课程统计明细接口。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.core import security
from app.core.responses import success_response
from app.schemas.common import Envelope
from app.schemas.learner_statistics import LearnerDetailData, LearnerDetailQuery
from app.services.learner_statistics import get_learner_statistics
from app.services.session import CurrentSession, DatabaseDependency, get_current_session

router = APIRouter(tags=["statistics"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]
LearnerDetailQueryDependency = Annotated[LearnerDetailQuery, Query()]


@router.get(
    "/management/statistics/learners/{userId}",
    response_model=Envelope[LearnerDetailData],
)
def read_learner_statistics(
    request: Request,
    userId: str,  # noqa: N803
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    query: LearnerDetailQueryDependency,
) -> JSONResponse:
    request_id = str(getattr(request.state, "request_id", "") or security.random_token())
    data = get_learner_statistics(db, current, userId, query)
    return JSONResponse(
        content=success_response(data, request_id).model_dump(mode="json"),
        headers={"Cache-Control": "no-store"},
    )
