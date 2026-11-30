"""P1-03 测验服务：配置、题目、作答、判分、快照、幂等与独立统计。

所有写路径都在事务内使用行锁：开始作答锁定课程/测验，保存与交卷先锁本人 attempt，
题目管理锁定课程/测验后再锁题目。因而开始快照与题目变更互斥，完整答案保存与交卷判分
互斥；数据库触发器继续作为最后一道不可变快照与已提交答案锁。
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, cast
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.security import utc_now
from app.models.course import Course
from app.models.quiz import Quiz, QuizAnswer, QuizAttempt, QuizOption, QuizQuestion
from app.schemas.quiz import (
    AvailableQuizData,
    AvailableQuizItem,
    LearnerQuizAnswer,
    LearnerQuizOption,
    LearnerQuizQuestion,
    LearnerQuizSummary,
    ManagementQuizData,
    ManagementQuizOption,
    ManagementQuizQuestion,
    QuizAnswerInput,
    QuizAttemptData,
    QuizAttemptStatus,
    QuizAvailableQuery,
    QuizDescriptionData,
    QuizLatestAttempt,
    QuizLearnerStatisticsItem,
    QuizOptionInput,
    QuizQuestionInput,
    QuizQuestionResult,
    QuizQuestionType,
    QuizQuestionTypeGuide,
    QuizResultData,
    QuizScoreDistributionItem,
    QuizSelectedOption,
    QuizStatisticsData,
    QuizStatisticsQuery,
    SaveQuizAnswersRequest,
    SubmitQuizAttemptRequest,
    UpdateQuizQuestionRequest,
    UpsertQuizRequest,
    validate_question_options,
)
from app.services.course_access import (
    CourseAccess,
    load_visible_course,
    resolve_access,
    validation_error,
)
from app.services.course_catalog import iso_utc
from app.services.idempotency import (
    IDEMPOTENCY_RETENTION,
    request_fingerprint,
    require_idempotency_key,
)
from app.services.media_cleanup import write_operation_log
from app.services.permissions import permissions_for_roles
from app.services.session import AuthError, CurrentSession

_ACTIVE_STATUSES = ("STARTED", "IN_PROGRESS")
_SHANGHAI = ZoneInfo("Asia/Shanghai")


@dataclass(frozen=True)
class QuizWriteResult:
    data: Any
    http_status: int = 200


def _require_take_permission(current: CurrentSession) -> None:
    permissions = permissions_for_roles(role.code for role in current.user.roles)
    if "quiz:take" not in permissions:
        raise AuthError(403, "FORBIDDEN", "Quiz take permission is required")


def _management_access(current: CurrentSession) -> CourseAccess:
    permissions = permissions_for_roles(role.code for role in current.user.roles)
    if "quiz:manage:own" not in permissions:
        raise AuthError(403, "FORBIDDEN", "Quiz management permission is required")
    return resolve_access(current)


def _version_conflict(version: int, *, course_version: int | None = None) -> AuthError:
    data: dict[str, int] = {"version": version}
    if course_version is not None:
        data["courseVersion"] = course_version
    return AuthError(409, "VERSION_CONFLICT", "Resource has been modified", data=data)


def _not_found(code: str, message: str) -> AuthError:
    return AuthError(404, code, message)


def _required_iso(value: datetime | None) -> str:
    result = iso_utc(value)
    if result is None:
        raise AuthError(500, "INTERNAL_ERROR", "Resource timestamp is missing")
    return result


def _average_score(value: object) -> float | None:
    if value is None:
        return None
    return float(Decimal(str(value)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def _course_quiz(db: Session, course_id: str, *, for_update: bool = False) -> tuple[Course, Quiz]:
    statement = (
        select(Course, Quiz).join(Quiz, Quiz.course_id == Course.id).where(Course.id == course_id)
    )
    if for_update:
        statement = statement.with_for_update()
    row = db.execute(statement).first()
    if row is not None:
        return row[0], row[1]
    course = db.scalar(select(Course).where(Course.id == course_id))
    if course is None or course.status != "PUBLISHED":
        raise _not_found("COURSE_NOT_FOUND", "Course not found")
    raise _not_found("QUIZ_NOT_ENABLED", "Quiz is not enabled")


def _assert_learner_available(course: Course, quiz: Quiz) -> None:
    if course.status != "PUBLISHED":
        raise _not_found("COURSE_NOT_FOUND", "Course not found")
    if not quiz.enabled:
        raise _not_found("QUIZ_NOT_ENABLED", "Quiz is not enabled")


def _learner_quiz(db: Session, course_id: str, *, for_update: bool = False) -> tuple[Course, Quiz]:
    course, quiz = _course_quiz(db, course_id, for_update=for_update)
    _assert_learner_available(course, quiz)
    return course, quiz


def _writable_quiz(db: Session, quiz_id: str) -> Quiz:
    """进行中作答的状态检查；课程下架或测验关闭属于状态冲突。"""
    statement = (
        select(Course, Quiz)
        .join(Quiz, Quiz.course_id == Course.id)
        .where(Quiz.id == quiz_id)
        .with_for_update()
    )
    row = db.execute(statement).first()
    if row is None:
        raise _not_found("QUIZ_NOT_ENABLED", "Quiz is not enabled")
    course, quiz = row
    if course.status != "PUBLISHED":
        raise AuthError(409, "COURSE_NOT_PUBLISHED", "Course is not published")
    if not quiz.enabled:
        raise AuthError(409, "QUIZ_NOT_ENABLED", "Quiz is not enabled")
    return quiz


def _management_quiz(
    db: Session,
    current: CurrentSession,
    course_id: str,
    *,
    create: bool = False,
    for_update: bool = True,
) -> tuple[Course, Quiz | None, CourseAccess]:
    access = _management_access(current)
    course = load_visible_course(db, course_id, access, for_update=for_update)
    quiz_statement = select(Quiz).where(Quiz.course_id == course_id)
    if for_update:
        quiz_statement = quiz_statement.with_for_update()
    quiz = db.scalar(quiz_statement)
    if quiz is None and not create:
        raise _not_found("NOT_FOUND", "Quiz configuration not found")
    return course, quiz, access


def _owned_attempt(
    db: Session, current: CurrentSession, attempt_id: str, *, for_update: bool = False
) -> QuizAttempt:
    statement = select(QuizAttempt).where(QuizAttempt.id == attempt_id)
    if for_update:
        statement = statement.with_for_update()
    attempt = db.scalar(statement)
    if attempt is None or attempt.user_id != current.user.id:
        raise _not_found("ATTEMPT_NOT_FOUND", "Quiz attempt not found")
    return attempt


def _live_questions(db: Session, quiz_id: str) -> list[tuple[QuizQuestion, list[QuizOption]]]:
    questions = list(
        db.scalars(
            select(QuizQuestion)
            .where(QuizQuestion.quiz_id == quiz_id)
            .order_by(QuizQuestion.sort_order, QuizQuestion.id)
        )
    )
    if not questions:
        return []
    options = list(
        db.scalars(
            select(QuizOption)
            .where(QuizOption.question_id.in_([question.id for question in questions]))
            .order_by(QuizOption.sort_order, QuizOption.id)
        )
    )
    by_question: dict[str, list[QuizOption]] = {question.id: [] for question in questions}
    for option in options:
        by_question[option.question_id].append(option)
    return [(question, by_question[question.id]) for question in questions]


def _snapshot_questions(attempt: QuizAttempt) -> list[dict[str, Any]]:
    snapshot = attempt.question_snapshot
    if not isinstance(snapshot, list) or any(not isinstance(item, dict) for item in snapshot):
        raise AuthError(500, "INTERNAL_ERROR", "Invalid question snapshot")
    return snapshot


def _question_snapshot(question: QuizQuestion, options: list[QuizOption]) -> dict[str, Any]:
    return {
        "questionId": question.id,
        "type": question.type,
        "stem": question.stem,
        "score": int(question.score),
        "sortOrder": int(question.sort_order),
        "options": [
            {
                "id": option.id,
                "text": option.text,
                "sortOrder": int(option.sort_order),
                "correct": bool(option.is_correct),
            }
            for option in options
        ],
    }


def _management_option(option: QuizOption) -> ManagementQuizOption:
    return ManagementQuizOption(
        id=option.id,
        text=option.text,
        correct=bool(option.is_correct),
        sortOrder=int(option.sort_order),
    )


def _management_question(
    question: QuizQuestion, options: list[QuizOption]
) -> ManagementQuizQuestion:
    return ManagementQuizQuestion(
        id=question.id,
        type=cast("QuizQuestionType", question.type),
        stem=question.stem,
        score=int(question.score),
        sortOrder=int(question.sort_order),
        version=int(question.version),
        options=[_management_option(option) for option in options],
    )


def _management_data(
    quiz: Quiz, questions: list[tuple[QuizQuestion, list[QuizOption]]]
) -> ManagementQuizData:
    return ManagementQuizData(
        id=quiz.id,
        courseId=quiz.course_id,
        enabled=bool(quiz.enabled),
        title=quiz.title,
        description=quiz.description,
        version=int(quiz.version),
        questionCount=len(questions),
        totalScore=sum(int(question.score) for question, _ in questions),
        questions=[_management_question(question, options) for question, options in questions],
    )


def _learner_question(snapshot: Mapping[str, Any]) -> LearnerQuizQuestion:
    raw_options = snapshot.get("options")
    options = raw_options if isinstance(raw_options, list) else []
    return LearnerQuizQuestion(
        id=str(snapshot["questionId"]),
        type=cast("QuizQuestionType", str(snapshot["type"])),
        stem=str(snapshot["stem"]),
        score=int(snapshot["score"]),
        sortOrder=int(snapshot["sortOrder"]),
        options=[
            LearnerQuizOption(id=str(option["id"]), text=str(option["text"]))
            for option in options
            if isinstance(option, Mapping)
        ],
    )


def _attempt_data(db: Session, attempt: QuizAttempt) -> QuizAttemptData:
    quiz = db.get(Quiz, attempt.quiz_id)
    if quiz is None:
        raise AuthError(500, "INTERNAL_ERROR", "Quiz configuration is missing")
    snapshot = _snapshot_questions(attempt)
    stored_answers = {
        answer.question_id: answer
        for answer in db.scalars(
            select(QuizAnswer)
            .where(QuizAnswer.attempt_id == attempt.id)
            .order_by(QuizAnswer.question_id)
        )
    }
    answers: list[LearnerQuizAnswer] = []
    for question in snapshot:
        question_id = str(question["questionId"])
        answer = stored_answers.get(question_id)
        selected = [] if answer is None else [str(value) for value in answer.selected_option_ids]
        answers.append(LearnerQuizAnswer(questionId=question_id, optionIds=selected))
    return QuizAttemptData(
        attemptId=attempt.id,
        status=cast(QuizAttemptStatus, attempt.status),
        version=int(attempt.version),
        startedAt=_required_iso(attempt.started_at),
        quiz=LearnerQuizSummary(
            title=quiz.title,
            description=quiz.description,
            questionCount=len(snapshot),
            totalScore=sum(int(question["score"]) for question in snapshot),
        ),
        questions=[_learner_question(question) for question in snapshot],
        answers=answers,
        answeredCount=sum(bool(answer.optionIds) for answer in answers),
    )


def _latest_attempt(attempt: QuizAttempt | None) -> QuizLatestAttempt | None:
    if attempt is None or attempt.score is None or attempt.total_score is None:
        return None
    return QuizLatestAttempt(
        id=attempt.id,
        score=int(attempt.score),
        totalScore=int(attempt.total_score),
        submittedAt=_required_iso(attempt.submitted_at),
    )


def _result_data(db: Session, attempt: QuizAttempt) -> QuizResultData:
    if (
        attempt.status != "SUBMITTED"
        or attempt.score is None
        or attempt.total_score is None
        or attempt.submitted_at is None
    ):
        raise AuthError(500, "INTERNAL_ERROR", "Submitted attempt result is incomplete")
    answers = {
        answer.question_id: answer
        for answer in db.scalars(select(QuizAnswer).where(QuizAnswer.attempt_id == attempt.id))
    }
    results: list[QuizQuestionResult] = []
    for question in _snapshot_questions(attempt):
        question_id = str(question["questionId"])
        answer = answers.get(question_id)
        if answer is None or answer.earned_score is None:
            raise AuthError(500, "INTERNAL_ERROR", "Submitted answer result is incomplete")
        raw_options = question.get("options")
        options = raw_options if isinstance(raw_options, list) else []
        option_text = {
            str(option["id"]): str(option["text"])
            for option in options
            if isinstance(option, Mapping)
        }
        selected_ids = [str(value) for value in answer.selected_option_ids]
        results.append(
            QuizQuestionResult(
                questionId=question_id,
                type=cast("QuizQuestionType", str(question["type"])),
                stem=str(question["stem"]),
                score=int(answer.earned_score),
                totalScore=int(question["score"]),
                selectedOptions=[
                    QuizSelectedOption(optionId=option_id, text=option_text[option_id])
                    for option_id in selected_ids
                ],
            )
        )
    return QuizResultData(
        attemptId=attempt.id,
        status="SUBMITTED",
        score=int(attempt.score),
        totalScore=int(attempt.total_score),
        submittedAt=_required_iso(attempt.submitted_at),
        questionResults=results,
    )


def _replay(
    db: Session, *, user_id: str, path: str, key: str, fingerprint: str
) -> QuizWriteResult | None:
    row = (
        db.execute(
            text(
                "SELECT request_hash, response_snapshot, expires_at FROM idempotency_keys"
                " WHERE user_id=:user_id AND path=:path AND idempotency_key=:key FOR UPDATE"
            ),
            {"user_id": user_id, "path": path, "key": key},
        )
        .mappings()
        .first()
    )
    if row is None:
        return None
    expires_at = row["expires_at"]
    if isinstance(expires_at, datetime) and expires_at <= utc_now():
        db.execute(
            text(
                "DELETE FROM idempotency_keys WHERE user_id=:user_id AND path=:path"
                " AND idempotency_key=:key"
            ),
            {"user_id": user_id, "path": path, "key": key},
        )
        return None
    if str(row["request_hash"]) != fingerprint:
        raise AuthError(409, "IDEMPOTENCY_CONFLICT", "Idempotency key request conflict")
    raw = row["response_snapshot"]
    snapshot = json.loads(raw) if isinstance(raw, str) else raw
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("data"), dict):
        raise AuthError(500, "INTERNAL_ERROR", "Invalid idempotency snapshot")
    return QuizWriteResult(
        data=snapshot["data"], http_status=int(str(snapshot.get("httpStatus", 200)))
    )


def _store(
    db: Session,
    *,
    user_id: str,
    path: str,
    key: str,
    fingerprint: str,
    data: Mapping[str, Any],
    http_status: int,
) -> None:
    now = utc_now()
    db.execute(
        text(
            "INSERT INTO idempotency_keys"
            " (id, user_id, path, idempotency_key, request_hash, response_snapshot,"
            "  created_at, expires_at)"
            " VALUES (:id, :user_id, :path, :key, :fingerprint, :snapshot, :now, :expires_at)"
        ),
        {
            "id": str(uuid4()),
            "user_id": user_id,
            "path": path,
            "key": key,
            "fingerprint": fingerprint,
            "snapshot": json.dumps(
                {"httpStatus": http_status, "data": dict(data)},
                ensure_ascii=False,
                separators=(",", ":"),
            ),
            "now": now,
            "expires_at": now + IDEMPOTENCY_RETENTION,
        },
    )


def _duplicate_key(exc: DBAPIError, constraint: str) -> bool:
    original = getattr(exc, "orig", exc)
    args = tuple(getattr(original, "args", ()) or ())
    return bool(args and args[0] == 1062 and constraint in str(original))


_QUIZ_SIGNALS: dict[str, tuple[int, str, str]] = {
    "QUIZ_QUESTION_HAS_ACTIVE_ATTEMPTS": (
        409,
        "QUIZ_HAS_ACTIVE_ATTEMPTS",
        "Quiz has active attempts",
    ),
    "QUIZ_OPTION_HAS_ACTIVE_ATTEMPTS": (
        409,
        "QUIZ_HAS_ACTIVE_ATTEMPTS",
        "Quiz has active attempts",
    ),
    "QUIZ_ANSWER_SCOPE_MISMATCH": (409, "QUIZ_ANSWER_INVALID", "Quiz answer scope is invalid"),
    "QUIZ_ANSWER_SNAPSHOT_MISMATCH": (
        409,
        "QUIZ_SNAPSHOT_CONFLICT",
        "Question snapshot does not match",
    ),
    "QUIZ_SCORE_INVALID": (409, "QUIZ_SCORE_INVALID", "Quiz score is invalid"),
    "SUBMITTED_ANSWER_LOCKED": (409, "ATTEMPT_ALREADY_SUBMITTED", "Attempt is already submitted"),
    "SUBMITTED_ATTEMPT_LOCKED": (409, "ATTEMPT_ALREADY_SUBMITTED", "Attempt is already submitted"),
    "SUBMITTED_ATTEMPT_ANSWERS_REQUIRED": (
        409,
        "ATTEMPT_ANSWERS_REQUIRED",
        "Attempt answers are incomplete",
    ),
    "QUIZ_OPTION_MISMATCH": (
        400,
        "VALIDATION_ERROR",
        "Selected option does not belong to the question",
    ),
    "QUIZ_ATTEMPT_SNAPSHOT_LOCKED": (
        409,
        "QUIZ_SNAPSHOT_CONFLICT",
        "Question snapshot is immutable",
    ),
    "QUIZ_QUESTION_SCOPE_IMMUTABLE": (
        409,
        "INVALID_STATE_TRANSITION",
        "Question scope is immutable",
    ),
    "QUIZ_OPTION_SCOPE_IMMUTABLE": (409, "INVALID_STATE_TRANSITION", "Option scope is immutable"),
}


def _mapped_db_error(exc: DBAPIError) -> Exception:
    original = getattr(exc, "orig", exc)
    args = tuple(getattr(original, "args", ()) or ())
    literal = str(args[1]).strip() if len(args) >= 2 else ""
    if literal in _QUIZ_SIGNALS:
        status, code, message = _QUIZ_SIGNALS[literal]
        return AuthError(status, code, message)
    message = str(original)
    for token, (status, code, signal_message) in _QUIZ_SIGNALS.items():
        if token in message:
            return AuthError(status, code, signal_message)
    if _duplicate_key(exc, "uk_quiz_questions_quiz_sort"):
        return validation_error("sortOrder", "Sort order already exists")
    if _duplicate_key(exc, "uk_quiz_options_question_sort"):
        return validation_error("options", "Option sort order already exists")
    if _duplicate_key(exc, "uk_quizzes_course"):
        return _version_conflict(0)
    return exc


def _recover_idempotency(
    db: Session,
    exc: DBAPIError,
    *,
    user_id: str,
    path: str,
    key: str,
    fingerprint: str,
) -> QuizWriteResult | None:
    if not _duplicate_key(exc, "uk_idempotency_scope"):
        return None
    db.rollback()
    recovered = _replay(db, user_id=user_id, path=path, key=key, fingerprint=fingerprint)
    if recovered is None:
        raise AuthError(409, "IDEMPOTENCY_CONFLICT", "Idempotency key request conflict") from exc
    return recovered


def start_attempt(
    db: Session,
    current: CurrentSession,
    course_id: str,
    idempotency_key: str | None,
) -> QuizWriteResult:
    _require_take_permission(current)
    key = require_idempotency_key(idempotency_key)
    path = f"/courses/{course_id}/quiz/attempts"
    fingerprint = request_fingerprint({})
    course, quiz = _course_quiz(db, course_id, for_update=True)
    replayed = _replay(db, user_id=current.user.id, path=path, key=key, fingerprint=fingerprint)
    if replayed is not None:
        return replayed
    _assert_learner_available(course, quiz)
    questions = _live_questions(db, quiz.id)
    if not questions:
        raise AuthError(409, "QUIZ_HAS_NO_QUESTIONS", "Quiz has no questions")
    attempt = db.scalar(
        select(QuizAttempt)
        .where(
            QuizAttempt.quiz_id == quiz.id,
            QuizAttempt.user_id == current.user.id,
            QuizAttempt.status.in_(_ACTIVE_STATUSES),
        )
        .order_by(QuizAttempt.started_at.desc(), QuizAttempt.id.desc())
        .with_for_update()
    )
    http_status = 200
    if attempt is None:
        attempt = QuizAttempt(
            quiz_id=quiz.id,
            user_id=current.user.id,
            status="STARTED",
            question_snapshot=[
                _question_snapshot(question, options) for question, options in questions
            ],
            version=0,
            started_at=utc_now(),
            updated_at=utc_now(),
        )
        db.add(attempt)
        http_status = 201
    try:
        db.flush()
        data = _attempt_data(db, attempt).model_dump(mode="json")
        _store(
            db,
            user_id=current.user.id,
            path=path,
            key=key,
            fingerprint=fingerprint,
            data=data,
            http_status=http_status,
        )
        db.commit()
    except DBAPIError as exc:
        db.rollback()
        recovered = _recover_idempotency(
            db, exc, user_id=current.user.id, path=path, key=key, fingerprint=fingerprint
        )
        if recovered is not None:
            return recovered
        raise _mapped_db_error(exc) from exc
    return QuizWriteResult(data=data, http_status=http_status)


def _validate_answer_snapshot(
    db: Session, attempt: QuizAttempt, payload: Sequence[QuizAnswerInput]
) -> dict[str, list[str]]:
    snapshot = _snapshot_questions(attempt)
    questions = {str(question["questionId"]): question for question in snapshot}
    selected: dict[str, list[str]] = {}
    seen: set[str] = set()
    for answer in payload:
        question_id = answer.questionId
        if question_id in seen:
            raise validation_error("answers", "Duplicate questionId in answer snapshot")
        seen.add(question_id)
        question = questions.get(question_id)
        if question is None:
            raise validation_error("answers", "Question does not belong to this attempt")
        option_ids = list(dict.fromkeys(answer.optionIds))
        if len(option_ids) != len(answer.optionIds):
            raise validation_error("answers", "Duplicate optionId in answer snapshot")
        question_type = str(question["type"])
        if option_ids and question_type in {"SINGLE_CHOICE", "TRUE_FALSE"} and len(option_ids) != 1:
            raise validation_error(
                "answers", "Single-choice and true/false answers select one option"
            )
        raw_options = question.get("options")
        options = raw_options if isinstance(raw_options, list) else []
        snapshot_option_ids = {
            str(option["id"]) for option in options if isinstance(option, Mapping)
        }
        if any(option_id not in snapshot_option_ids for option_id in option_ids):
            raise validation_error("answers", "Option does not belong to the question snapshot")
        selected[question_id] = option_ids
    current_option_ids = set(
        db.scalars(select(QuizOption.id).where(QuizOption.question_id.in_(list(questions))))
    )
    if any(
        option_id not in current_option_ids
        for option_ids in selected.values()
        for option_id in option_ids
    ):
        raise validation_error("answers", "Option no longer belongs to the current quiz")
    return {question_id: selected.get(question_id, []) for question_id in questions}


def save_answers(
    db: Session,
    current: CurrentSession,
    attempt_id: str,
    payload: SaveQuizAnswersRequest,
) -> QuizAttemptData:
    _require_take_permission(current)
    attempt = _owned_attempt(db, current, attempt_id)
    if attempt.status not in _ACTIVE_STATUSES:
        raise AuthError(409, "ATTEMPT_ALREADY_SUBMITTED", "Attempt is already submitted")
    _writable_quiz(db, attempt.quiz_id)
    attempt = _owned_attempt(db, current, attempt_id, for_update=True)
    if attempt.status not in _ACTIVE_STATUSES:
        raise AuthError(409, "ATTEMPT_ALREADY_SUBMITTED", "Attempt is already submitted")
    if payload.version != int(attempt.version):
        raise _version_conflict(int(attempt.version))
    snapshot = _snapshot_questions(attempt)
    selected = _validate_answer_snapshot(db, attempt, payload.answers)
    existing = {
        answer.question_id: answer
        for answer in db.scalars(select(QuizAnswer).where(QuizAnswer.attempt_id == attempt.id))
    }
    snapshot_ids = {str(question["questionId"]) for question in snapshot}
    for question_id in set(existing) - snapshot_ids:
        db.delete(existing[question_id])
    for question in snapshot:
        question_id = str(question["questionId"])
        answer = existing.get(question_id)
        if answer is None:
            answer = QuizAnswer(
                attempt_id=attempt.id,
                question_id=question_id,
                selected_option_ids=[],
                earned_score=None,
                question_snapshot=question,
                updated_at=utc_now(),
            )
            db.add(answer)
        answer.selected_option_ids = selected[question_id]
        answer.earned_score = None
        answer.question_snapshot = question
        answer.updated_at = utc_now()
    attempt.status = "IN_PROGRESS"
    attempt.version = int(attempt.version) + 1
    attempt.updated_at = utc_now()
    try:
        db.flush()
        result = _attempt_data(db, attempt)
        db.commit()
    except DBAPIError as exc:
        db.rollback()
        raise _mapped_db_error(exc) from exc
    return result


def _earned_score(question: Mapping[str, Any], selected: Sequence[str]) -> int:
    raw_options = question.get("options")
    options = raw_options if isinstance(raw_options, list) else []
    correct = {
        str(option["id"])
        for option in options
        if isinstance(option, Mapping) and bool(option.get("correct"))
    }
    return int(question["score"]) if selected and set(selected) == correct else 0


def submit_attempt(
    db: Session,
    current: CurrentSession,
    attempt_id: str,
    payload: SubmitQuizAttemptRequest,
    idempotency_key: str | None,
) -> QuizWriteResult:
    _require_take_permission(current)
    key = require_idempotency_key(idempotency_key)
    path = f"/quiz-attempts/{attempt_id}/submit"
    fingerprint = request_fingerprint({"version": payload.version})
    attempt = _owned_attempt(db, current, attempt_id)
    if attempt.status == "SUBMITTED":
        replayed = _replay(
            db, user_id=current.user.id, path=path, key=key, fingerprint=fingerprint
        )
        if replayed is not None:
            return replayed
        raise AuthError(409, "ATTEMPT_ALREADY_SUBMITTED", "Attempt is already submitted")
    if attempt.status not in _ACTIVE_STATUSES:
        raise AuthError(409, "ATTEMPT_NOT_IN_PROGRESS", "Attempt is not in progress")
    _writable_quiz(db, attempt.quiz_id)
    attempt = _owned_attempt(db, current, attempt_id, for_update=True)
    replayed = _replay(db, user_id=current.user.id, path=path, key=key, fingerprint=fingerprint)
    if replayed is not None:
        return replayed
    if attempt.status == "SUBMITTED":
        raise AuthError(409, "ATTEMPT_ALREADY_SUBMITTED", "Attempt is already submitted")
    if payload.version != int(attempt.version):
        raise _version_conflict(int(attempt.version))
    snapshot = _snapshot_questions(attempt)
    existing = {
        answer.question_id: answer
        for answer in db.scalars(select(QuizAnswer).where(QuizAnswer.attempt_id == attempt.id))
    }
    total_score = 0
    score = 0
    for question in snapshot:
        question_id = str(question["questionId"])
        answer = existing.get(question_id)
        selected = [] if answer is None else [str(value) for value in answer.selected_option_ids]
        earned = _earned_score(question, selected)
        if answer is None:
            answer = QuizAnswer(
                attempt_id=attempt.id,
                question_id=question_id,
                selected_option_ids=[],
                earned_score=None,
                question_snapshot=question,
                updated_at=utc_now(),
            )
            db.add(answer)
        answer.selected_option_ids = selected
        answer.earned_score = earned
        answer.question_snapshot = question
        answer.updated_at = utc_now()
        total_score += int(question["score"])
        score += earned
    now = utc_now()
    attempt.status = "SUBMITTED"
    attempt.score = score
    attempt.total_score = total_score
    attempt.submitted_at = now
    attempt.updated_at = now
    attempt.version = int(attempt.version) + 1
    try:
        db.flush()
        data = _result_data(db, attempt).model_dump(mode="json")
        _store(
            db,
            user_id=current.user.id,
            path=path,
            key=key,
            fingerprint=fingerprint,
            data=data,
            http_status=200,
        )
        db.commit()
    except DBAPIError as exc:
        db.rollback()
        recovered = _recover_idempotency(
            db, exc, user_id=current.user.id, path=path, key=key, fingerprint=fingerprint
        )
        if recovered is not None:
            return recovered
        raise _mapped_db_error(exc) from exc
    return QuizWriteResult(data=data, http_status=200)


def get_attempt_result(db: Session, current: CurrentSession, attempt_id: str) -> QuizResultData:
    _require_take_permission(current)
    attempt = _owned_attempt(db, current, attempt_id)
    if attempt.status != "SUBMITTED":
        raise AuthError(409, "ATTEMPT_NOT_SUBMITTED", "Attempt has not been submitted")
    return _result_data(db, attempt)


def get_management_quiz(db: Session, current: CurrentSession, course_id: str) -> ManagementQuizData:
    _, quiz, _ = _management_quiz(db, current, course_id, for_update=False)
    assert quiz is not None
    return _management_data(quiz, _live_questions(db, quiz.id))


def put_management_quiz(
    db: Session,
    current: CurrentSession,
    course_id: str,
    payload: UpsertQuizRequest,
    request_id: str,
) -> QuizWriteResult:
    course, quiz, _ = _management_quiz(db, current, course_id, create=True)
    created = quiz is None
    if quiz is None:
        if payload.version != 0:
            raise _version_conflict(0, course_version=int(course.version))
        quiz = Quiz(
            course_id=course_id,
            enabled=payload.enabled,
            title=payload.title,
            description=payload.description,
            version=0,
        )
        db.add(quiz)
    else:
        if payload.version != int(quiz.version):
            raise _version_conflict(int(quiz.version), course_version=int(course.version))
        changed = (
            bool(quiz.enabled) != payload.enabled
            or quiz.title != payload.title
            or quiz.description != payload.description
        )
        if changed:
            quiz.enabled = payload.enabled
            quiz.title = payload.title
            quiz.description = payload.description
            quiz.version = int(quiz.version) + 1
            quiz.updated_at = utc_now()
    assert quiz is not None
    try:
        db.flush()
        result = _management_data(quiz, _live_questions(db, quiz.id))
        write_operation_log(
            db,
            operator_id=current.user.id,
            action="QUIZ_CONFIG_SAVE",
            target_type="quiz",
            target_id=quiz.id,
            detail={"courseId": course_id, "version": int(quiz.version), "created": created},
            request_id=request_id,
        )
        db.commit()
    except DBAPIError as exc:
        db.rollback()
        raise _mapped_db_error(exc) from exc
    return QuizWriteResult(data=result, http_status=201 if created else 200)


def _ensure_question_sort_free(
    db: Session, quiz_id: str, sort_order: int, *, excluding: str | None = None
) -> None:
    statement = select(QuizQuestion.id).where(
        QuizQuestion.quiz_id == quiz_id, QuizQuestion.sort_order == sort_order
    )
    if excluding is not None:
        statement = statement.where(QuizQuestion.id != excluding)
    if db.scalar(statement) is not None:
        raise validation_error("sortOrder", "Sort order already exists")


def create_question(
    db: Session,
    current: CurrentSession,
    course_id: str,
    payload: QuizQuestionInput,
    request_id: str,
) -> ManagementQuizQuestion:
    _, quiz, _ = _management_quiz(db, current, course_id)
    assert quiz is not None
    _ensure_question_sort_free(db, quiz.id, payload.sortOrder)
    question = QuizQuestion(
        id=str(uuid4()),
        quiz_id=quiz.id,
        type=payload.type,
        stem=payload.stem,
        score=payload.score,
        sort_order=payload.sortOrder,
        version=0,
    )
    db.add(question)
    options = [
        QuizOption(
            id=str(uuid4()),
            question_id=question.id,
            text=option.text,
            is_correct=option.correct,
            sort_order=index,
        )
        for index, option in enumerate(payload.options, start=1)
    ]
    quiz.version = int(quiz.version) + 1
    quiz.updated_at = utc_now()
    try:
        # ORM 未声明跨表关系，先插入题目再插入选项，确保 canonical 外键顺序正确。
        db.flush()
        db.add_all(options)
        db.flush()
        result = _management_question(question, options)
        write_operation_log(
            db,
            operator_id=current.user.id,
            action="QUIZ_QUESTION_CREATE",
            target_type="quiz_question",
            target_id=question.id,
            detail={"courseId": course_id, "quizId": quiz.id, "sortOrder": payload.sortOrder},
            request_id=request_id,
        )
        db.commit()
    except DBAPIError as exc:
        db.rollback()
        raise _mapped_db_error(exc) from exc
    return result


def _question_for_update(db: Session, quiz_id: str, question_id: str) -> QuizQuestion:
    question = db.scalar(
        select(QuizQuestion)
        .where(QuizQuestion.id == question_id, QuizQuestion.quiz_id == quiz_id)
        .with_for_update()
    )
    if question is None:
        raise _not_found("NOT_FOUND", "Quiz question not found")
    return question


def _has_active_attempts(db: Session, quiz_id: str) -> bool:
    return (
        db.scalar(
            select(QuizAttempt.id)
            .where(QuizAttempt.quiz_id == quiz_id, QuizAttempt.status.in_(_ACTIVE_STATUSES))
            .limit(1)
        )
        is not None
    )


def _validate_next_options(question_type: QuizQuestionType, options: list[QuizOption]) -> None:
    inputs = [
        QuizOptionInput(text=option.text, correct=bool(option.is_correct)) for option in options
    ]
    try:
        validate_question_options(question_type, inputs)
    except ValueError as exc:
        raise validation_error("options", str(exc)) from exc


def update_question(
    db: Session,
    current: CurrentSession,
    course_id: str,
    question_id: str,
    payload: UpdateQuizQuestionRequest,
    request_id: str,
) -> ManagementQuizQuestion:
    _, quiz, _ = _management_quiz(db, current, course_id)
    assert quiz is not None
    question = _question_for_update(db, quiz.id, question_id)
    if payload.version != int(question.version):
        raise _version_conflict(int(question.version))
    options = list(
        db.scalars(
            select(QuizOption)
            .where(QuizOption.question_id == question.id)
            .order_by(QuizOption.sort_order, QuizOption.id)
        )
    )
    next_type = cast("QuizQuestionType", payload.type or question.type)
    if payload.options is not None:
        validate_question_options(next_type, payload.options)
    elif payload.type is not None:
        _validate_next_options(next_type, options)
    next_sort = question.sort_order if payload.sortOrder is None else payload.sortOrder
    if next_sort != question.sort_order:
        _ensure_question_sort_free(db, quiz.id, next_sort, excluding=question.id)

    options_changed = payload.options is not None and [
        (option.text, bool(option.correct)) for option in payload.options
    ] != [(option.text, bool(option.is_correct)) for option in options]
    active = _has_active_attempts(db, quiz.id)
    if options_changed and payload.options is not None:
        if active and len(payload.options) != len(options):
            raise AuthError(409, "QUIZ_HAS_ACTIVE_ATTEMPTS", "Quiz has active attempts")
        if active:
            # 保留进行中作答已选选项 ID；只更新实时文本/答案，历史判分仍使用开始快照。
            for index, option_input in enumerate(payload.options):
                options[index].text = option_input.text
                options[index].is_correct = option_input.correct
        else:
            db.execute(delete(QuizOption).where(QuizOption.question_id == question.id))
            options = [
                QuizOption(
                    question_id=question.id,
                    text=option.text,
                    is_correct=option.correct,
                    sort_order=index,
                )
                for index, option in enumerate(payload.options, start=1)
            ]
            db.add_all(options)

    changed = (
        question.type != next_type
        or question.stem != (question.stem if payload.stem is None else payload.stem)
        or question.score != (question.score if payload.score is None else payload.score)
        or question.sort_order != next_sort
        or options_changed
    )
    if changed:
        question.type = next_type
        if payload.stem is not None:
            question.stem = payload.stem
        if payload.score is not None:
            question.score = payload.score
        question.sort_order = next_sort
        question.version = int(question.version) + 1
        question.updated_at = utc_now()
        quiz.version = int(quiz.version) + 1
        quiz.updated_at = utc_now()
    try:
        db.flush()
        if payload.options is not None:
            options = list(
                db.scalars(
                    select(QuizOption)
                    .where(QuizOption.question_id == question.id)
                    .order_by(QuizOption.sort_order, QuizOption.id)
                )
            )
        result = _management_question(question, options)
        write_operation_log(
            db,
            operator_id=current.user.id,
            action="QUIZ_QUESTION_UPDATE",
            target_type="quiz_question",
            target_id=question.id,
            detail={"courseId": course_id, "quizId": quiz.id, "version": int(question.version)},
            request_id=request_id,
        )
        db.commit()
    except DBAPIError as exc:
        db.rollback()
        raise _mapped_db_error(exc) from exc
    return result


def delete_question(
    db: Session,
    current: CurrentSession,
    course_id: str,
    question_id: str,
    request_id: str,
) -> None:
    _, quiz, _ = _management_quiz(db, current, course_id)
    assert quiz is not None
    question = _question_for_update(db, quiz.id, question_id)
    if _has_active_attempts(db, quiz.id):
        raise AuthError(409, "QUIZ_HAS_ACTIVE_ATTEMPTS", "Quiz has active attempts")
    db.execute(delete(QuizOption).where(QuizOption.question_id == question.id))
    db.delete(question)
    quiz.version = int(quiz.version) + 1
    quiz.updated_at = utc_now()
    try:
        db.flush()
        write_operation_log(
            db,
            operator_id=current.user.id,
            action="QUIZ_QUESTION_DELETE",
            target_type="quiz_question",
            target_id=question.id,
            detail={"courseId": course_id, "quizId": quiz.id},
            request_id=request_id,
        )
        db.commit()
    except DBAPIError as exc:
        db.rollback()
        raise _mapped_db_error(exc) from exc


def _escape_like(value: str) -> str:
    return value.replace("!", "!!").replace("%", "!%").replace("_", "!_")


def _available_filters(query: QuizAvailableQuery) -> tuple[list[str], dict[str, Any]]:
    clauses = ["c.status='PUBLISHED'", "q.enabled=1"]
    params: dict[str, Any] = {}
    if query.keyword:
        clauses.append("(c.title LIKE :keyword ESCAPE '!' OR q.title LIKE :keyword ESCAPE '!')")
        params["keyword"] = f"%{_escape_like(query.keyword)}%"
    if query.courseId:
        clauses.append("c.id=:course_id")
        params["course_id"] = query.courseId
    if query.answered is True:
        clauses.append(
            "EXISTS (SELECT 1 FROM quiz_attempts answered"
            " WHERE answered.quiz_id=q.id AND answered.user_id=:user_id"
            " AND answered.status='SUBMITTED')"
        )
    elif query.answered is False:
        clauses.append(
            "NOT EXISTS (SELECT 1 FROM quiz_attempts answered"
            " WHERE answered.quiz_id=q.id AND answered.user_id=:user_id"
            " AND answered.status='SUBMITTED')"
        )
    return clauses, params


def list_available_quizzes(
    db: Session, current: CurrentSession, query: QuizAvailableQuery
) -> AvailableQuizData:
    _require_take_permission(current)
    clauses, params = _available_filters(query)
    params["user_id"] = current.user.id
    where = " AND ".join(clauses)
    total = int(
        db.execute(
            text(
                f"SELECT COUNT(*) FROM quizzes q JOIN courses c ON c.id=q.course_id WHERE {where}"
            ),
            params,
        ).scalar_one()
    )
    rows = (
        db.execute(
            text(
                "SELECT c.id AS course_id, c.title AS course_title, q.title AS quiz_title,"
                " (SELECT COUNT(*) FROM quiz_questions qq WHERE qq.quiz_id=q.id) AS question_count,"
                " (SELECT COALESCE(SUM(qq.score),0) FROM quiz_questions qq"
                "  WHERE qq.quiz_id=q.id) AS total_score,"
                " latest.id AS attempt_id, latest.score AS latest_score,"
                " latest.total_score AS latest_total_score, latest.submitted_at"
                " FROM quizzes q JOIN courses c ON c.id=q.course_id"
                " LEFT JOIN quiz_attempts latest ON latest.id=("
                "  SELECT a.id FROM quiz_attempts a"
                "  WHERE a.quiz_id=q.id AND a.user_id=:user_id AND a.status='SUBMITTED'"
                "  ORDER BY a.started_at DESC, a.id DESC LIMIT 1)"
                f" WHERE {where} ORDER BY c.published_at DESC, c.id DESC"
                " LIMIT :limit OFFSET :offset"
            ),
            {**params, "limit": query.pageSize, "offset": (query.page - 1) * query.pageSize},
        )
        .mappings()
        .all()
    )
    items: list[AvailableQuizItem] = []
    for row in rows:
        latest = None
        if row["attempt_id"] is not None:
            latest = QuizLatestAttempt(
                id=str(row["attempt_id"]),
                score=int(row["latest_score"]),
                totalScore=int(row["latest_total_score"]),
                submittedAt=_required_iso(row["submitted_at"]),
            )
        items.append(
            AvailableQuizItem(
                course={"id": str(row["course_id"]), "title": str(row["course_title"])},
                quiz={
                    "title": str(row["quiz_title"]),
                    "questionCount": int(row["question_count"]),
                    "totalScore": int(row["total_score"]),
                },
                answered=latest is not None,
                latestAttempt=latest,
                action="RETAKE" if latest is not None else "START",
            )
        )
    return AvailableQuizData(
        items=items,
        total=total,
        page=query.page,
        pageSize=query.pageSize,
        totalPages=(total + query.pageSize - 1) // query.pageSize if total else 0,
    )


def get_quiz_description(
    db: Session, current: CurrentSession, course_id: str
) -> QuizDescriptionData:
    _require_take_permission(current)
    _, quiz = _learner_quiz(db, course_id)
    row = (
        db.execute(
            text(
                "SELECT COUNT(*) AS question_count, COALESCE(SUM(score),0) AS total_score"
                " FROM quiz_questions WHERE quiz_id=:quiz_id"
            ),
            {"quiz_id": quiz.id},
        )
        .mappings()
        .one()
    )
    latest = db.scalar(
        select(QuizAttempt)
        .where(
            QuizAttempt.quiz_id == quiz.id,
            QuizAttempt.user_id == current.user.id,
            QuizAttempt.status == "SUBMITTED",
        )
        .order_by(QuizAttempt.started_at.desc(), QuizAttempt.id.desc())
        .limit(1)
    )
    guides = [
        QuizQuestionTypeGuide(type="SINGLE_CHOICE", instruction="单选：选择一个选项"),
        QuizQuestionTypeGuide(type="MULTIPLE_CHOICE", instruction="多选：选择一个或多个选项"),
        QuizQuestionTypeGuide(type="TRUE_FALSE", instruction="判断：选择正确或错误"),
    ]
    return QuizDescriptionData(
        title=quiz.title,
        description=quiz.description,
        questionCount=int(row["question_count"]),
        totalScore=int(row["total_score"]),
        optional=True,
        allowRetake=True,
        questionTypes=guides,
        latestAttempt=_latest_attempt(latest),
    )


def _statistics_window(query: QuizStatisticsQuery) -> tuple[datetime | None, datetime | None]:
    start = (
        None
        if query.dateFrom is None
        else datetime.combine(query.dateFrom, time.min, _SHANGHAI)
        .astimezone(UTC)
        .replace(tzinfo=None)
    )
    end = (
        None
        if query.dateTo is None
        else datetime.combine(query.dateTo + timedelta(days=1), time.min, _SHANGHAI)
        .astimezone(UTC)
        .replace(tzinfo=None)
    )
    return start, end


def get_quiz_statistics(
    db: Session, current: CurrentSession, query: QuizStatisticsQuery
) -> QuizStatisticsData:
    access = _management_access(current)
    clauses = ["a.status='SUBMITTED'"]
    params: dict[str, Any] = {}
    if not access.is_administrator:
        clauses.append("c.lecturer_id=:scope_lecturer_id")
        params["scope_lecturer_id"] = current.user.id
    if query.courseId:
        clauses.append("q.course_id=:course_id")
        params["course_id"] = query.courseId
    if query.quizId:
        clauses.append("a.quiz_id=:quiz_id")
        params["quiz_id"] = query.quizId
    if query.userId:
        clauses.append("a.user_id=:user_id")
        params["user_id"] = query.userId
    date_from, date_to = _statistics_window(query)
    if date_from is not None:
        clauses.append("a.submitted_at>=:date_from")
        params["date_from"] = date_from
    if date_to is not None:
        clauses.append("a.submitted_at<:date_to")
        params["date_to"] = date_to
    where = " AND ".join(clauses)
    cte = (
        "WITH filtered_attempts AS ("
        " SELECT a.id, a.quiz_id, a.user_id, a.score, a.total_score, a.submitted_at,"
        "        u.display_name"
        " FROM quiz_attempts a"
        " JOIN quizzes q ON q.id=a.quiz_id"
        " JOIN courses c ON c.id=q.course_id"
        " JOIN users u ON u.id=a.user_id"
        f" WHERE {where})"
    )
    summary = (
        db.execute(
            text(
                cte
                + " SELECT COUNT(DISTINCT user_id) AS participant_count, COUNT(*) AS attempt_count,"
                " AVG(score) AS average_score,"
                " COALESCE(SUM(CASE WHEN score / total_score < 0.6 THEN 1 ELSE 0 END),0) AS low,"
                " COALESCE(SUM(CASE WHEN score / total_score >= 0.6"
                "                   AND score / total_score < 0.8 THEN 1 ELSE 0 END),0) AS middle,"
                " COALESCE(SUM(CASE WHEN score / total_score >= 0.8 THEN 1 ELSE 0 END),0) AS high"
                " FROM filtered_attempts"
            ),
            params,
        )
        .mappings()
        .one()
    )
    order_by = {
        "latestSubmittedAt": "latest_submitted_at DESC, user_id ASC",
        "attemptCount": "attempt_count DESC, latest_submitted_at DESC, user_id ASC",
        "latestScore": "latest_score DESC, latest_submitted_at DESC, user_id ASC",
        "displayName": "display_name ASC, user_id ASC",
    }[query.sort]
    rows = (
        db.execute(
            text(
                cte + ", ranked_attempts AS ("
                " SELECT fa.*, ROW_NUMBER() OVER (PARTITION BY user_id"
                "          ORDER BY submitted_at DESC, id DESC) AS rn"
                " FROM filtered_attempts fa)"
                " SELECT user_id, MAX(display_name) AS display_name, COUNT(*) AS attempt_count,"
                "        MAX(CASE WHEN rn=1 THEN score END) AS latest_score,"
                "        MAX(CASE WHEN rn=1 THEN submitted_at END) AS latest_submitted_at"
                " FROM ranked_attempts GROUP BY user_id"
                f" ORDER BY {order_by} LIMIT :limit OFFSET :offset"
            ),
            {**params, "limit": query.pageSize, "offset": (query.page - 1) * query.pageSize},
        )
        .mappings()
        .all()
    )
    participant_count = int(summary["participant_count"])
    items = [
        QuizLearnerStatisticsItem(
            learner={"id": str(row["user_id"]), "displayName": str(row["display_name"])},
            attemptCount=int(row["attempt_count"]),
            latestScore=int(row["latest_score"]),
            latestSubmittedAt=_required_iso(row["latest_submitted_at"]),
        )
        for row in rows
    ]
    return QuizStatisticsData(
        participantCount=participant_count,
        attemptCount=int(summary["attempt_count"]),
        averageScore=_average_score(summary["average_score"]),
        scoreDistribution=[
            QuizScoreDistributionItem(range="0-59", count=int(summary["low"])),
            QuizScoreDistributionItem(range="60-79", count=int(summary["middle"])),
            QuizScoreDistributionItem(range="80-100", count=int(summary["high"])),
        ],
        items=items,
        total=participant_count,
        page=query.page,
        pageSize=query.pageSize,
        totalPages=(participant_count + query.pageSize - 1) // query.pageSize
        if participant_count
        else 0,
    )
