"""课程无限评论接口。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.core import security
from app.core.responses import success_response
from app.schemas.comment import CommentItem, CommentListData, CommentListQuery, CreateCommentRequest
from app.schemas.common import Envelope
from app.services.comments import create_comment, list_comments
from app.services.session import CurrentSession, DatabaseDependency, get_current_session

router = APIRouter(tags=["comments"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]
CommentQueryDependency = Annotated[CommentListQuery, Query()]
_NO_STORE = {"Cache-Control": "no-store"}


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "") or security.random_token())


def _success_json[T](data: T, request_id: str, status_code: int = 200) -> JSONResponse:
    return JSONResponse(
        content=success_response(data, request_id).model_dump(mode="json"),
        status_code=status_code,
        headers=_NO_STORE,
    )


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
