"""管理员评论处置接口。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse

from app.core import security
from app.core.responses import success_response
from app.schemas.comment_moderation import (
    AdminCommentListData,
    AdminCommentQuery,
    ModerationData,
    ModerationRequest,
)
from app.schemas.common import Envelope
from app.services.comment_moderation import list_admin_comments, moderate_comment
from app.services.session import CurrentSession, DatabaseDependency, get_current_session

router = APIRouter(tags=["admin-comments"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]
CommentQueryDependency = Annotated[AdminCommentQuery, Query()]
IdempotencyKeyHeader = Annotated[str | None, Header(alias="Idempotency-Key")]
_NO_STORE = {"Cache-Control": "no-store"}


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "") or security.random_token())


def _success_json[T](data: T, request_id: str) -> JSONResponse:
    return JSONResponse(
        content=success_response(data, request_id).model_dump(mode="json"),
        status_code=200,
        headers=_NO_STORE,
    )


@router.get("/admin/comments", response_model=Envelope[AdminCommentListData])
def read_admin_comments(
    request: Request,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    query: CommentQueryDependency,
) -> JSONResponse:
    return _success_json(list_admin_comments(db, current, query), _request_id(request))


@router.post("/admin/comments/{commentId}/moderation", response_model=Envelope[ModerationData])
def submit_moderation(
    request: Request,
    commentId: str,  # noqa: N803
    payload: ModerationRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    return _success_json(
        moderate_comment(db, current, commentId, payload, idempotency_key, _request_id(request)),
        _request_id(request),
    )
