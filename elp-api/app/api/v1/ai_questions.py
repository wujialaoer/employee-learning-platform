"""P1 实时 AI 问答接口。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.core import security
from app.core.responses import success_response
from app.schemas.ai_question import AIQuestionData, AIQuestionRequest
from app.schemas.common import Envelope
from app.services.ai_questions import answer_question
from app.services.session import (
    CurrentSession,
    DatabaseDependency,
    SettingsDependency,
    get_current_session,
)

router = APIRouter(tags=["ai-questions"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]


@router.post(
    "/courses/{courseId}/ai/questions",
    response_model=Envelope[AIQuestionData],
)
def ask_ai_question(
    request: Request,
    courseId: str,  # noqa: N803
    payload: AIQuestionRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    settings: SettingsDependency,
) -> JSONResponse:
    request_id = str(getattr(request.state, "request_id", "") or security.random_token())
    data = answer_question(db, current, courseId, payload, settings, request_id=request_id)
    return JSONResponse(
        content=success_response(data, request_id).model_dump(mode="json"),
        headers={"Cache-Control": "no-store"},
    )
