"""课程评价查询与提交接口（API 设计 §8.10）。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.core import security
from app.core.responses import success_response
from app.schemas.common import Envelope
from app.schemas.review import CreateReviewRequest, ReviewItem, ReviewListData, ReviewListQuery
from app.services.reviews import create_review, list_reviews
from app.services.session import CurrentSession, DatabaseDependency, get_current_session

router = APIRouter(tags=["reviews"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]
ReviewQueryDependency = Annotated[ReviewListQuery, Query()]
_NO_STORE = {"Cache-Control": "no-store"}


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "") or security.random_token())


def _success_json[T](data: T, request_id: str, status_code: int = 200) -> JSONResponse:
    return JSONResponse(
        content=success_response(data, request_id).model_dump(mode="json"),
        status_code=status_code,
        headers=_NO_STORE,
    )


@router.get("/courses/{courseId}/reviews", response_model=Envelope[ReviewListData])
def read_reviews(
    request: Request,
    courseId: str,  # noqa: N803
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    query: ReviewQueryDependency,
) -> JSONResponse:
    return _success_json(list_reviews(db, current, courseId, query), _request_id(request))


@router.post("/courses/{courseId}/reviews", response_model=Envelope[ReviewItem], status_code=201)
def submit_review(
    request: Request,
    courseId: str,  # noqa: N803
    payload: CreateReviewRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    data = create_review(db, current, courseId, payload)
    return _success_json(data, _request_id(request), status_code=201)
