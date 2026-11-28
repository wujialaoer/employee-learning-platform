"""讲师评价列表与回复接口（API 设计 §10.2）。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.core import security
from app.core.responses import success_response
from app.schemas.common import Envelope
from app.schemas.review_reply import (
    ManagementReviewListData,
    ManagementReviewQuery,
    ReplyRequest,
    ReviewReplyData,
)
from app.services.review_replies import list_management_reviews, put_reply
from app.services.session import CurrentSession, DatabaseDependency, get_current_session

router = APIRouter(tags=["management-reviews"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]
ReviewQueryDependency = Annotated[ManagementReviewQuery, Query()]
_NO_STORE = {"Cache-Control": "no-store"}


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "") or security.random_token())


def _success_json[T](data: T, request_id: str) -> JSONResponse:
    return JSONResponse(
        content=success_response(data, request_id).model_dump(mode="json"),
        headers=_NO_STORE,
    )


@router.get("/management/reviews", response_model=Envelope[ManagementReviewListData])
def read_management_reviews(
    request: Request,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    query: ReviewQueryDependency,
) -> JSONResponse:
    return _success_json(list_management_reviews(db, current, query), _request_id(request))


@router.put("/management/reviews/{reviewId}/reply", response_model=Envelope[ReviewReplyData])
def save_review_reply(
    request: Request,
    reviewId: str,  # noqa: N803
    payload: ReplyRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    data = put_reply(db, current, reviewId, payload, _request_id(request))
    return _success_json(data, _request_id(request))
