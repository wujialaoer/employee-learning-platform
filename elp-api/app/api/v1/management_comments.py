"""讲师评论管理与多条回复接口。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.api.v1._http import request_id_of as _request_id
from app.api.v1._http import success_json as _success_json
from app.schemas.comment import CommentReply
from app.schemas.common import Envelope
from app.schemas.management_comment import (
    CreateCommentReplyRequest,
    ManagementCommentListData,
    ManagementCommentQuery,
)
from app.services.management_comments import create_comment_reply, list_management_comments
from app.services.session import CurrentSession, DatabaseDependency, get_current_session

router = APIRouter(tags=["management-comments"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]
CommentQueryDependency = Annotated[ManagementCommentQuery, Query()]


@router.get("/management/comments", response_model=Envelope[ManagementCommentListData])
def read_management_comments(
    request: Request,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    query: CommentQueryDependency,
) -> JSONResponse:
    return _success_json(list_management_comments(db, current, query), _request_id(request))


@router.post(
    "/management/comments/{commentId}/replies",
    response_model=Envelope[CommentReply],
    status_code=201,
)
def create_reply(
    request: Request,
    commentId: str,  # noqa: N803
    payload: CreateCommentReplyRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    return _success_json(
        create_comment_reply(db, current, commentId, payload, _request_id(request)),
        _request_id(request),
        201,
    )
