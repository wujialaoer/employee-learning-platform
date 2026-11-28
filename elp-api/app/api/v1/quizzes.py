"""P1-03 学员测验与讲师/管理员测验管理接口（API 设计 §13）。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse, Response

from app.core import security
from app.core.responses import success_response
from app.schemas.common import Envelope
from app.schemas.quiz import (
    AvailableQuizData,
    ManagementQuizData,
    ManagementQuizQuestion,
    QuizAttemptData,
    QuizAvailableQuery,
    QuizDescriptionData,
    QuizQuestionInput,
    QuizResultData,
    QuizStatisticsData,
    QuizStatisticsQuery,
    SaveQuizAnswersRequest,
    SubmitQuizAttemptRequest,
    UpdateQuizQuestionRequest,
    UpsertQuizRequest,
)
from app.services.quizzes import (
    create_question,
    delete_question,
    get_attempt_result,
    get_management_quiz,
    get_quiz_description,
    get_quiz_statistics,
    list_available_quizzes,
    put_management_quiz,
    save_answers,
    start_attempt,
    submit_attempt,
    update_question,
)
from app.services.session import CurrentSession, DatabaseDependency, get_current_session

router = APIRouter(tags=["quizzes"])
CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]
AvailableQueryDependency = Annotated[QuizAvailableQuery, Query()]
StatisticsQueryDependency = Annotated[QuizStatisticsQuery, Query()]
IdempotencyKeyHeader = Annotated[str | None, Header(alias="Idempotency-Key")]
_NO_STORE = {"Cache-Control": "no-store"}


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "") or security.random_token())


def _success_json[T](data: T, request_id: str, status_code: int = 200) -> JSONResponse:
    return JSONResponse(
        content=success_response(data, request_id).model_dump(mode="json"),
        status_code=status_code,
        headers=_NO_STORE,
    )


@router.get("/quizzes/available", response_model=Envelope[AvailableQuizData])
def read_available_quizzes(
    request: Request,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    query: AvailableQueryDependency,
) -> JSONResponse:
    return _success_json(list_available_quizzes(db, current, query), _request_id(request))


@router.get("/courses/{courseId}/quiz", response_model=Envelope[QuizDescriptionData])
def read_quiz_description(
    request: Request,
    courseId: str,  # noqa: N803 - API 契约使用 camelCase
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    return _success_json(get_quiz_description(db, current, courseId), _request_id(request))


@router.post("/courses/{courseId}/quiz/attempts", response_model=Envelope[QuizAttemptData])
def begin_quiz_attempt(
    request: Request,
    courseId: str,  # noqa: N803
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    result = start_attempt(db, current, courseId, idempotency_key)
    return _success_json(result.data, _request_id(request), status_code=result.http_status)


@router.put("/quiz-attempts/{attemptId}/answers", response_model=Envelope[QuizAttemptData])
def save_quiz_answers(
    request: Request,
    attemptId: str,  # noqa: N803
    payload: SaveQuizAnswersRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    return _success_json(save_answers(db, current, attemptId, payload), _request_id(request))


@router.post("/quiz-attempts/{attemptId}/submit", response_model=Envelope[QuizResultData])
def submit_quiz_attempt(
    request: Request,
    attemptId: str,  # noqa: N803
    payload: SubmitQuizAttemptRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    idempotency_key: IdempotencyKeyHeader = None,
) -> JSONResponse:
    result = submit_attempt(db, current, attemptId, payload, idempotency_key)
    return _success_json(result.data, _request_id(request), status_code=result.http_status)


@router.get("/quiz-attempts/{attemptId}", response_model=Envelope[QuizResultData])
def read_quiz_attempt_result(
    request: Request,
    attemptId: str,  # noqa: N803
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    return _success_json(get_attempt_result(db, current, attemptId), _request_id(request))


@router.get("/management/courses/{courseId}/quiz", response_model=Envelope[ManagementQuizData])
def read_management_quiz(
    request: Request,
    courseId: str,  # noqa: N803
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    return _success_json(get_management_quiz(db, current, courseId), _request_id(request))


@router.put("/management/courses/{courseId}/quiz", response_model=Envelope[ManagementQuizData])
def upsert_management_quiz(
    request: Request,
    courseId: str,  # noqa: N803
    payload: UpsertQuizRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    result = put_management_quiz(db, current, courseId, payload, _request_id(request))
    return _success_json(result.data, _request_id(request), status_code=result.http_status)


@router.post(
    "/management/courses/{courseId}/quiz/questions",
    response_model=Envelope[ManagementQuizQuestion],
    status_code=201,
)
def create_management_quiz_question(
    request: Request,
    courseId: str,  # noqa: N803
    payload: QuizQuestionInput,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    data = create_question(db, current, courseId, payload, _request_id(request))
    return _success_json(data, _request_id(request), status_code=201)


@router.patch(
    "/management/courses/{courseId}/quiz/questions/{questionId}",
    response_model=Envelope[ManagementQuizQuestion],
)
def update_management_quiz_question(
    request: Request,
    courseId: str,  # noqa: N803
    questionId: str,  # noqa: N803
    payload: UpdateQuizQuestionRequest,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> JSONResponse:
    data = update_question(db, current, courseId, questionId, payload, _request_id(request))
    return _success_json(data, _request_id(request))


@router.delete(
    "/management/courses/{courseId}/quiz/questions/{questionId}",
    status_code=204,
    response_class=Response,
)
def delete_management_quiz_question(
    request: Request,
    courseId: str,  # noqa: N803
    questionId: str,  # noqa: N803
    current: CurrentSessionDependency,
    db: DatabaseDependency,
) -> Response:
    delete_question(db, current, courseId, questionId, _request_id(request))
    return Response(status_code=204, headers=_NO_STORE)


@router.get("/management/quiz-statistics", response_model=Envelope[QuizStatisticsData])
def read_quiz_statistics(
    request: Request,
    current: CurrentSessionDependency,
    db: DatabaseDependency,
    query: StatisticsQueryDependency,
) -> JSONResponse:
    return _success_json(get_quiz_statistics(db, current, query), _request_id(request))
