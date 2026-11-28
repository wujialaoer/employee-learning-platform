"""P0 课程学习辅助读取接口。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.api.v1 import ai_questions
from app.core import security
from app.core.responses import success_response
from app.schemas.common import Envelope
from app.schemas.learning_assist import LearningAssistData
from app.services.media.assistance import get_learning_assist
from app.services.session import CurrentSession, DatabaseDependency, get_current_session

router = APIRouter(tags=["learning-assist"])
router.include_router(ai_questions.router)
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]


@router.get("/courses/{courseId}/learning-assist", response_model=Envelope[LearningAssistData])
def read_learning_assist(
    request: Request,
    courseId: str,  # noqa: N803
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    request_id = str(getattr(request.state, "request_id", "") or security.random_token())
    return JSONResponse(
        content=success_response(
            get_learning_assist(db, current, courseId), request_id
        ).model_dump(mode="json"),
        headers={"Cache-Control": "no-store"},
    )
