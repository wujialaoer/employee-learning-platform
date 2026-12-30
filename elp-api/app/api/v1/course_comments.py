"""课程无限评论接口。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.api.v1._http import request_id_of as _request_id
from app.api.v1._http import success_json as _success_json
from app.schemas.comment import CommentItem, CommentListData, CommentListQuery, CreateCommentRequest
from app.schemas.common import Envelope
from app.services.comments import create_comment, list_comments
from app.services.session import CurrentSession, DatabaseDependency, get_current_session

router = APIRouter(tags=["comments"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]
CommentQueryDependency = Annotated[CommentListQuery, Query()]


@router.get("/courses/{courseId}/comments", response_model=Envelope[CommentListData])
def read_comments(
    request: Request,
    courseId: str,  # noqa: N803
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    query: CommentQueryDependency,
) -> JSONResponse:
    return _success_json(list_comments(db, current, courseId, query), _request_id(request))


@router.post("/courses/{courseId}/comments", response_model=Envelope[CommentItem], status_code=201)
def submit_comment(
    request: Request,
    courseId: str,  # noqa: N803
    payload: CreateCommentRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    return _success_json(create_comment(db, current, courseId, payload), _request_id(request), 201)
