"""课程独立评分接口。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.core import security
from app.core.responses import success_response
from app.schemas.common import Envelope
from app.schemas.rating import RatingData, SaveRatingRequest
from app.services.ratings import get_rating
from app.services.ratings import save_rating as save_course_rating
from app.services.session import CurrentSession, DatabaseDependency, get_current_session

router = APIRouter(tags=["ratings"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]
_NO_STORE = {"Cache-Control": "no-store"}


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "") or security.random_token())


def _success_json(data: RatingData, request_id: str) -> JSONResponse:
    return JSONResponse(
        content=success_response(data, request_id).model_dump(mode="json"),
        status_code=200,
        headers=_NO_STORE,
    )


@router.get("/courses/{courseId}/rating", response_model=Envelope[RatingData])
def read_rating(
    request: Request,
    courseId: str,  # noqa: N803
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    return _success_json(get_rating(db, current, courseId), _request_id(request))


@router.put("/courses/{courseId}/rating", response_model=Envelope[RatingData])
def save_rating(
    request: Request,
    courseId: str,  # noqa: N803
    payload: SaveRatingRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    return _success_json(save_course_rating(db, current, courseId, payload), _request_id(request))
