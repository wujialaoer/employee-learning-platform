"""学习会话创建/恢复接口（API 设计 §8.6）。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.core import security
from app.core.responses import success_response
from app.schemas.common import Envelope
from app.schemas.learning_session import CreateLearningSessionRequest, LearningSessionData
from app.services.learning_sessions import create_or_resume_session
from app.services.session import (
    CurrentSession,
    DatabaseDependency,
    SettingsDependency,
    get_current_session,
)

router = APIRouter(tags=["learning-sessions"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]


@router.post(
    "/courses/{courseId}/learning-sessions",
    response_model=Envelope[LearningSessionData],
)
def create_learning_session(
    request: Request,
    courseId: str,  # noqa: N803
    payload: CreateLearningSessionRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    settings: SettingsDependency,
) -> JSONResponse:
    request_id = str(getattr(request.state, "request_id", "") or security.random_token())
    data = create_or_resume_session(db, current, courseId, payload, settings)
    return JSONResponse(
        content=success_response(data, request_id).model_dump(mode="json"),
        headers={"Cache-Control": "no-store"},
    )
