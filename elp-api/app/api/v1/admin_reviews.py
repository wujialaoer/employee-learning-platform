"""管理员评价查询与处置接口（API 设计 §10.3）。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse

from app.core import security
from app.core.responses import success_response
from app.schemas.common import Envelope
from app.schemas.review_moderation import (
    AdminReviewListData,
    AdminReviewQuery,
    ModerationData,
    ModerationRequest,
)
from app.services.review_moderation import list_admin_reviews, moderate_review
from app.services.session import CurrentSession, DatabaseDependency, get_current_session

router = APIRouter(tags=["admin-reviews"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]
ReviewQueryDependency = Annotated[AdminReviewQuery, Query()]
IdempotencyKeyHeader = Annotated[str | None, Header(alias="Idempotency-Key")]
_NO_STORE = {"Cache-Control": "no-store"}


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "") or security.random_token())


def _success_json[T](data: T, request_id: str) -> JSONResponse:
    return JSONResponse(
        content=success_response(data, request_id).model_dump(mode="json"),
        headers=_NO_STORE,
    )


@router.get("/admin/reviews", response_model=Envelope[AdminReviewListData])
def read_admin_reviews(
    request: Request,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    query: ReviewQueryDependency,
) -> JSONResponse:
    return _success_json(list_admin_reviews(db, current, query), _request_id(request))


@router.post(
    "/admin/reviews/{reviewId}/moderation",
    response_model=Envelope[ModerationData],
)
def submit_moderation(
    request: Request,
    reviewId: str,  # noqa: N803
    payload: ModerationRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    data = moderate_review(
        db, current, reviewId, payload, idempotency_key, _request_id(request)
    )
    return _success_json(data, _request_id(request))
