"""P1-03 测验后端契约测试（API §13，真实 MariaDB 13.0.2 隔离库）。"""

from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from typing import Any
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from fastapi import FastAPI
from httpx import Response
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from tests.test_courses_support import (
    ADMIN,
    EMPLOYEE,
    LECTURER_A,
    LECTURER_B,
    ActorFactory,
    actor_factory,
    assert_error,
    assert_ok,
    build_application,
    isolated_database,
    isolated_engine,
    iter_keys,
    learning_table_counts,
    reload,
    seed_category,
    seed_course,
    table_count,
    user_id_of,
)

FORBIDDEN_LEARNER_KEYS = {
    "correct",
    "correctOptionIds",
    "isCorrect",
    "answerExplanation",
    "is_correct",
}
SINGLE_QUESTION: dict[str, Any] = {
    "type": "SINGLE_CHOICE",
    "stem": "以下哪一项正确？",
    "score": 10,
    "sortOrder": 1,
    "options": [
        {"text": "选项 A", "correct": False},
        {"text": "选项 B", "correct": True},
    ],
}


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    with isolated_engine() as instance:
        yield instance


@pytest.fixture
def database(engine: Engine) -> Iterator[sessionmaker[Session]]:
    with isolated_database(engine) as factory:
        yield factory


@pytest.fixture
def db(database: sessionmaker[Session]) -> Iterator[Session]:
    with database() as session:
        yield session


@pytest.fixture
def application(database: sessionmaker[Session]) -> FastAPI:
    return build_application(database)


@pytest.fixture
def actors(application: FastAPI) -> Iterator[ActorFactory]:
    with actor_factory(application) as factory:
        yield factory


def _management_path(course_id: str) -> str:
    return f"/api/v1/management/courses/{course_id}/quiz"


def _seed_quiz_course(
    db: Session,
    *,
    owner: str = LECTURER_A,
    status: str = "PUBLISHED",
    enabled: bool = True,
    title: str = "课程测验",
) -> dict[str, str]:
    course = seed_course(
        db,
        lecturer_id=user_id_of(db, owner),
        category_id=seed_category(db, name=f"测验分类-{uuid4()}"),
        status=status,
        title=f"测验课程-{uuid4()}",
    )
    quiz_id = str(uuid4())
    db.execute(
        text(
            "INSERT INTO quizzes (id, course_id, enabled, title, description, version)"
            " VALUES (:id, :course_id, :enabled, :title, :description, 0)"
        ),
        {
            "id": quiz_id,
            "course_id": course["courseId"],
            "enabled": int(enabled),
            "title": title,
            "description": "本测验为选做测验，可重复作答。",
        },
    )
    db.commit()
    return {"courseId": course["courseId"], "quizId": quiz_id}


def _seed_question(
    db: Session,
    quiz_id: str,
    *,
    question_type: str = "SINGLE_CHOICE",
    score: int = 10,
    sort_order: int = 1,
    stem: str = "示例题目",
    option_texts: tuple[str, ...] = ("选项 A", "选项 B"),
    correct_indexes: tuple[int, ...] = (1,),
) -> dict[str, Any]:
    question_id = str(uuid4())
    db.execute(
        text(
            "INSERT INTO quiz_questions (id, quiz_id, type, stem, score, sort_order, version)"
            " VALUES (:id, :quiz_id, :type, :stem, :score, :sort_order, 0)"
        ),
        {
            "id": question_id,
            "quiz_id": quiz_id,
            "type": question_type,
            "stem": stem,
            "score": score,
            "sort_order": sort_order,
        },
    )
    options: list[dict[str, Any]] = []
    for index, option_text in enumerate(option_texts):
        option_id = str(uuid4())
        options.append({"id": option_id, "text": option_text, "correct": index in correct_indexes})
        db.execute(
            text(
                "INSERT INTO quiz_options (id, question_id, text, is_correct, sort_order)"
                " VALUES (:id, :question_id, :text, :correct, :sort_order)"
            ),
            {
                "id": option_id,
                "question_id": question_id,
                "text": option_text,
                "correct": int(index in correct_indexes),
                "sort_order": index + 1,
            },
        )
    db.commit()
    return {"id": question_id, "type": question_type, "score": score, "options": options}


def _put_config(
    actor: Any,
    course_id: str,
    *,
    version: int = 0,
    enabled: bool = True,
    title: str = "课程测验",
) -> Response:
    return actor.client.put(
        _management_path(course_id),
        json={
            "enabled": enabled,
            "title": title,
            "description": "完成测验，检验学习成果。",
            "version": version,
        },
        headers=actor.headers(),
    )


def _post_question(actor: Any, course_id: str, payload: dict[str, Any]) -> Response:
    return actor.client.post(
        f"{_management_path(course_id)}/questions", json=payload, headers=actor.headers()
    )


def _start(actor: Any, course_id: str, key: str) -> Response:
    return actor.client.post(
        f"/api/v1/courses/{course_id}/quiz/attempts",
        headers=actor.headers({"Idempotency-Key": key}),
    )


def _save(actor: Any, attempt_id: str, version: int, answers: list[dict[str, Any]]) -> Response:
    return actor.client.put(
        f"/api/v1/quiz-attempts/{attempt_id}/answers",
        json={"version": version, "answers": answers},
        headers=actor.headers(),
    )


def _submit(actor: Any, attempt_id: str, version: int, key: str | None) -> Response:
    headers = actor.headers()
    if key is not None:
        headers["Idempotency-Key"] = key
    return actor.client.post(
        f"/api/v1/quiz-attempts/{attempt_id}/submit",
        json={"version": version},
        headers=headers,
    )


def _assert_learner_safe(value: Any) -> None:
    assert not FORBIDDEN_LEARNER_KEYS.intersection(set(iter_keys(value)))


def _complete_attempt(
    actor: Any,
    course_id: str,
    *,
    option_index: int,
    key: str,
) -> dict[str, Any]:
    started = assert_ok(_start(actor, course_id, key), status_code=201)
    question = started["questions"][0]
    saved = assert_ok(
        _save(
            actor,
            started["attemptId"],
            0,
            [
                {
                    "questionId": question["id"],
                    "optionIds": [question["options"][option_index]["id"]],
                }
            ],
        )
    )
    return assert_ok(_submit(actor, started["attemptId"], saved["version"], f"{key}-submit"))


def test_management_configuration_question_crud_and_version_conflicts(
    actors: ActorFactory, db: Session
) -> None:
    lecturer = actors.login(LECTURER_A)
    course = seed_course(
        db,
        lecturer_id=lecturer.user_id,
        category_id=seed_category(db, name="测验管理分类"),
        title="测验管理课程",
    )
    course_id = course["courseId"]
    path = _management_path(course_id)

    created = assert_ok(_put_config(lecturer, course_id), status_code=201)
    assert created["enabled"] is True and created["version"] == 0
    assert created["questionCount"] == 0 and created["questions"] == []
    assert assert_ok(lecturer.client.get(path))["id"] == created["id"]

    updated = assert_ok(_put_config(lecturer, course_id, title="更新后的测验"))
    assert updated["version"] == 1 and updated["title"] == "更新后的测验"
    conflict = assert_error(
        _put_config(lecturer, course_id, title="过期配置"), 409, "VERSION_CONFLICT"
    )
    assert conflict["data"]["version"] == 1

    question = assert_ok(_post_question(lecturer, course_id, SINGLE_QUESTION), status_code=201)
    assert question["version"] == 0
    assert [option["correct"] for option in question["options"]] == [False, True]
    assert_error(
        _post_question(lecturer, course_id, {**SINGLE_QUESTION, "sortOrder": 1}),
        400,
        "VALIDATION_ERROR",
    )

    patched = assert_ok(
        lecturer.client.patch(
            f"{path}/questions/{question['id']}",
            json={"version": 0, "stem": "修改后的题干", "score": 20},
            headers=lecturer.headers(),
        )
    )
    assert patched["version"] == 1 and patched["score"] == 20 and patched["stem"] == "修改后的题干"
    assert_error(
        lecturer.client.patch(
            f"{path}/questions/{question['id']}",
            json={"version": 0, "stem": "过期修改"},
            headers=lecturer.headers(),
        ),
        409,
        "VERSION_CONFLICT",
    )

    deleted = lecturer.client.delete(
        f"{path}/questions/{question['id']}", headers=lecturer.headers()
    )
    assert deleted.status_code == 204 and deleted.content == b""
    assert deleted.headers["cache-control"] == "no-store"
    current = assert_ok(lecturer.client.get(path))
    assert current["questions"] == [] and current["questionCount"] == 0


def test_question_validation_and_management_scope(actors: ActorFactory, db: Session) -> None:
    lecturer_a = actors.login(LECTURER_A)
    lecturer_b = actors.login(LECTURER_B)
    admin = actors.login(ADMIN)
    employee = actors.login(EMPLOYEE)
    own = seed_course(
        db,
        lecturer_id=lecturer_a.user_id,
        category_id=seed_category(db, name="范围分类"),
        title="讲师甲课程",
    )
    other = seed_course(
        db,
        lecturer_id=lecturer_b.user_id,
        category_id=seed_category(db, name="范围分类二"),
        title="讲师乙课程",
    )

    assert_error(lecturer_b.client.get(_management_path(own["courseId"])), 404, "COURSE_NOT_FOUND")
    assert_error(_put_config(lecturer_b, own["courseId"]), 404, "COURSE_NOT_FOUND")
    assert_error(employee.client.get(_management_path(own["courseId"])), 403, "FORBIDDEN")
    assert_error(_put_config(employee, own["courseId"]), 403, "FORBIDDEN")

    assert_ok(_put_config(admin, own["courseId"]), status_code=201)
    assert_ok(_post_question(admin, own["courseId"], SINGLE_QUESTION), status_code=201)
    assert_ok(_put_config(lecturer_b, other["courseId"]), status_code=201)

    invalid_multiple = {
        **SINGLE_QUESTION,
        "sortOrder": 2,
        "type": "MULTIPLE_CHOICE",
        "options": [{"text": "A", "correct": False}, {"text": "B", "correct": False}],
    }
    assert_error(_post_question(admin, own["courseId"], invalid_multiple), 400, "VALIDATION_ERROR")
    invalid_true_false = {
        **SINGLE_QUESTION,
        "sortOrder": 3,
        "type": "TRUE_FALSE",
        "options": [{"text": "是", "correct": True}, {"text": "否", "correct": False}],
    }
    assert_error(
        _post_question(admin, own["courseId"], invalid_true_false), 400, "VALIDATION_ERROR"
    )
    assert_ok(lecturer_a.client.get("/api/v1/management/quiz-statistics"))
    employee_stats = employee.client.get("/api/v1/management/quiz-statistics")
    assert_error(employee_stats, 403, "FORBIDDEN")


def test_learner_visibility_eligibility_and_answer_hiding(
    actors: ActorFactory, db: Session
) -> None:
    employee = actors.login(EMPLOYEE)
    admin = actors.login(ADMIN)
    enabled = _seed_quiz_course(db)
    question = _seed_question(db, enabled["quizId"])
    disabled = _seed_quiz_course(db, enabled=False, title="关闭测验")
    _seed_question(db, disabled["quizId"])
    draft = _seed_quiz_course(db, status="DRAFT", title="草稿测验")
    _seed_question(db, draft["quizId"])
    empty = _seed_quiz_course(db, title="空测验")

    available = assert_ok(employee.client.get("/api/v1/quizzes/available"))
    assert {item["course"]["id"] for item in available["items"]} == {
        enabled["courseId"],
        empty["courseId"],
    }
    enabled_item = next(
        item for item in available["items"] if item["course"]["id"] == enabled["courseId"]
    )
    assert enabled_item["action"] == "START"
    description = assert_ok(employee.client.get(f"/api/v1/courses/{enabled['courseId']}/quiz"))
    assert description["optional"] is True and description["allowRetake"] is True
    assert description["latestAttempt"] is None
    _assert_learner_safe(description)

    started = assert_ok(_start(employee, enabled["courseId"], "visibility-start"), status_code=201)
    assert started["status"] == "STARTED" and started["version"] == 0
    assert set(started["questions"][0]["options"][0]) == {"id", "text"}
    _assert_learner_safe(started)

    assert_error(
        employee.client.get(f"/api/v1/courses/{disabled['courseId']}/quiz"),
        404,
        "QUIZ_NOT_ENABLED",
    )
    assert_error(_start(employee, disabled["courseId"], "disabled-start"), 404, "QUIZ_NOT_ENABLED")
    assert_error(
        employee.client.get(f"/api/v1/courses/{draft['courseId']}/quiz"),
        404,
        "COURSE_NOT_FOUND",
    )
    assert_error(_start(employee, draft["courseId"], "draft-start"), 404, "COURSE_NOT_FOUND")
    assert_error(_start(employee, empty["courseId"], "empty-start"), 409, "QUIZ_HAS_NO_QUESTIONS")
    assert_error(admin.client.get("/api/v1/quizzes/available"), 403, "FORBIDDEN")
    assert question["id"] == started["questions"][0]["id"]


def test_start_save_submit_retake_and_learning_isolation(actors: ActorFactory, db: Session) -> None:
    employee = actors.login(EMPLOYEE)
    other = actors.login(LECTURER_B)
    seeded = _seed_quiz_course(db)
    single = _seed_question(db, seeded["quizId"], score=10, sort_order=1)
    multiple = _seed_question(
        db,
        seeded["quizId"],
        question_type="MULTIPLE_CHOICE",
        score=20,
        sort_order=2,
        stem="多选题",
        option_texts=("A", "B", "C"),
        correct_indexes=(0, 2),
    )
    before = learning_table_counts(db)

    started = assert_ok(_start(employee, seeded["courseId"], "flow-start"), status_code=201)
    attempt_id = started["attemptId"]
    resumed = assert_ok(_start(employee, seeded["courseId"], "flow-resume"))
    assert resumed["attemptId"] == attempt_id
    assert_error(
        employee.client.get(f"/api/v1/quiz-attempts/{attempt_id}"),
        409,
        "ATTEMPT_NOT_SUBMITTED",
    )

    saved = assert_ok(
        _save(
            employee,
            attempt_id,
            0,
            [{"questionId": single["id"], "optionIds": [single["options"][1]["id"]]}],
        )
    )
    assert saved["version"] == 1 and saved["status"] == "IN_PROGRESS"
    assert saved["answeredCount"] == 1
    assert len(saved["answers"]) == 2
    assert (
        next(answer for answer in saved["answers"] if answer["questionId"] == multiple["id"])[
            "optionIds"
        ]
        == []
    )
    assert table_count(db, "quiz_answers") == 2
    _assert_learner_safe(saved)

    assert_error(_save(employee, attempt_id, 0, []), 409, "VERSION_CONFLICT")
    assert_error(
        _save(
            employee,
            attempt_id,
            1,
            [
                {
                    "questionId": single["id"],
                    "optionIds": [option["id"] for option in single["options"]],
                }
            ],
        ),
        400,
        "VALIDATION_ERROR",
    )
    assert_error(
        _save(
            employee,
            attempt_id,
            1,
            [{"questionId": str(uuid4()), "optionIds": []}],
        ),
        400,
        "VALIDATION_ERROR",
    )

    replaced = assert_ok(
        _save(
            employee,
            attempt_id,
            1,
            [
                {
                    "questionId": multiple["id"],
                    "optionIds": [multiple["options"][0]["id"], multiple["options"][2]["id"]],
                }
            ],
        )
    )
    assert replaced["version"] == 2 and replaced["answeredCount"] == 1
    assert_error(_submit(employee, attempt_id, 1, "stale-submit"), 409, "VERSION_CONFLICT")
    result = assert_ok(_submit(employee, attempt_id, 2, "flow-submit"))
    assert result["status"] == "SUBMITTED" and result["score"] == 20 and result["totalScore"] == 30
    by_question = {item["questionId"]: item for item in result["questionResults"]}
    assert by_question[single["id"]]["score"] == 0
    assert by_question[multiple["id"]]["score"] == 20
    _assert_learner_safe(result)
    assert assert_ok(employee.client.get(f"/api/v1/quiz-attempts/{attempt_id}")) == result
    assert_error(other.client.get(f"/api/v1/quiz-attempts/{attempt_id}"), 404, "ATTEMPT_NOT_FOUND")
    assert_error(_save(employee, attempt_id, 3, []), 409, "ATTEMPT_ALREADY_SUBMITTED")
    assert_error(
        _submit(employee, attempt_id, 3, "different-submit-key"), 409, "ATTEMPT_ALREADY_SUBMITTED"
    )

    center = assert_ok(
        employee.client.get(
            "/api/v1/quizzes/available",
            params={"courseId": seeded["courseId"], "answered": True},
        )
    )
    assert center["total"] == 1 and center["items"][0]["action"] == "RETAKE"
    assert center["items"][0]["latestAttempt"]["score"] == 20
    unanswered = assert_ok(
        employee.client.get(
            "/api/v1/quizzes/available",
            params={"courseId": seeded["courseId"], "answered": False},
        )
    )
    assert unanswered["total"] == 0

    retake = assert_ok(_start(employee, seeded["courseId"], "flow-retake"), status_code=201)
    assert retake["attemptId"] != attempt_id and retake["status"] == "STARTED"
    empty_result = assert_ok(_submit(employee, retake["attemptId"], 0, "flow-empty-submit"))
    assert empty_result["score"] == 0 and empty_result["totalScore"] == 30
    assert all(
        item["score"] == 0 and item["selectedOptions"] == []
        for item in empty_result["questionResults"]
    )
    assert table_count(db, "quiz_attempts") == 2
    assert learning_table_counts(db) == before


def test_idempotency_replay_and_failed_request_does_not_claim_key(
    actors: ActorFactory, db: Session
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = _seed_quiz_course(db)
    question = _seed_question(db, seeded["quizId"])

    missing_start = employee.client.post(
        f"/api/v1/courses/{seeded['courseId']}/quiz/attempts", headers=employee.headers()
    )
    assert_error(missing_start, 400, "INVALID_REQUEST")
    assert table_count(db, "quiz_attempts") == 0 and table_count(db, "idempotency_keys") == 0

    first = assert_ok(_start(employee, seeded["courseId"], "start-idem"), status_code=201)
    replay = assert_ok(_start(employee, seeded["courseId"], "start-idem"), status_code=201)
    assert replay == first and table_count(db, "quiz_attempts") == 1
    saved = assert_ok(
        _save(
            employee,
            first["attemptId"],
            0,
            [{"questionId": question["id"], "optionIds": [question["options"][1]["id"]]}],
        )
    )
    assert_error(_submit(employee, first["attemptId"], 1, None), 400, "INVALID_REQUEST")
    assert_error(_submit(employee, first["attemptId"], 0, "submit-idem"), 409, "VERSION_CONFLICT")
    submitted = assert_ok(_submit(employee, first["attemptId"], 1, "submit-idem"))
    submitted_replay = assert_ok(_submit(employee, first["attemptId"], 1, "submit-idem"))
    assert submitted_replay == submitted
    assert_error(
        _submit(employee, first["attemptId"], 0, "submit-idem"), 409, "IDEMPOTENCY_CONFLICT"
    )
    assert table_count(db, "quiz_attempts") == 1
    assert table_count(db, "quiz_answers") == 1
    assert table_count(db, "idempotency_keys") == 2
    assert saved["version"] == 1


def test_submitted_snapshot_is_frozen_across_edit_and_delete(
    actors: ActorFactory, db: Session
) -> None:
    lecturer = actors.login(LECTURER_A)
    employee = actors.login(EMPLOYEE)
    seeded = _seed_quiz_course(db)
    question = assert_ok(
        _post_question(lecturer, seeded["courseId"], SINGLE_QUESTION), status_code=201
    )
    started = assert_ok(_start(employee, seeded["courseId"], "snapshot-start"), status_code=201)
    attempt_id = started["attemptId"]
    original_option_id = started["questions"][0]["options"][1]["id"]

    # 进行中允许同数量选项编辑，但必须保留选项 ID；判分仍以开始快照为准。
    edited = assert_ok(
        lecturer.client.patch(
            f"{_management_path(seeded['courseId'])}/questions/{question['id']}",
            json={
                "version": 0,
                "stem": "实时题干已修改",
                "score": 99,
                "options": [
                    {"text": "修改 A", "correct": True},
                    {"text": "修改 B", "correct": False},
                ],
            },
            headers=lecturer.headers(),
        )
    )
    assert edited["version"] == 1 and edited["options"][1]["id"] == original_option_id
    saved = assert_ok(
        _save(
            employee,
            attempt_id,
            0,
            [{"questionId": question["id"], "optionIds": [original_option_id]}],
        )
    )
    result = assert_ok(_submit(employee, attempt_id, saved["version"], "snapshot-submit"))
    assert result["score"] == 10 and result["totalScore"] == 10
    assert result["questionResults"][0]["stem"] == SINGLE_QUESTION["stem"]
    assert result["questionResults"][0]["selectedOptions"][0]["text"] == "选项 B"

    reload(db)
    frozen_attempt = db.execute(
        text("SELECT question_snapshot FROM quiz_attempts WHERE id=:id"), {"id": attempt_id}
    ).scalar_one()
    frozen_answer = db.execute(
        text("SELECT question_snapshot FROM quiz_answers WHERE attempt_id=:id"), {"id": attempt_id}
    ).scalar_one()
    deleted = lecturer.client.delete(
        f"{_management_path(seeded['courseId'])}/questions/{question['id']}",
        headers=lecturer.headers(),
    )
    assert deleted.status_code == 204
    assert assert_ok(employee.client.get(f"/api/v1/quiz-attempts/{attempt_id}")) == result
    assert (
        db.execute(
            text("SELECT question_snapshot FROM quiz_attempts WHERE id=:id"), {"id": attempt_id}
        ).scalar_one()
        == frozen_attempt
    )
    assert (
        db.execute(
            text("SELECT question_snapshot FROM quiz_answers WHERE attempt_id=:id"),
            {"id": attempt_id},
        ).scalar_one()
        == frozen_answer
    )


def test_active_attempt_mutation_and_state_conflicts(actors: ActorFactory, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    employee = actors.login(EMPLOYEE)
    seeded = _seed_quiz_course(db)
    question = assert_ok(
        _post_question(lecturer, seeded["courseId"], SINGLE_QUESTION), status_code=201
    )
    started = assert_ok(_start(employee, seeded["courseId"], "active-start"), status_code=201)
    attempt_id = started["attemptId"]
    path = f"{_management_path(seeded['courseId'])}/questions/{question['id']}"

    assert_error(
        lecturer.client.delete(path, headers=lecturer.headers()), 409, "QUIZ_HAS_ACTIVE_ATTEMPTS"
    )
    assert_error(
        lecturer.client.patch(
            path,
            json={
                "version": 0,
                "options": [
                    {"text": "A", "correct": True},
                    {"text": "B", "correct": False},
                    {"text": "C", "correct": False},
                ],
            },
            headers=lecturer.headers(),
        ),
        409,
        "QUIZ_HAS_ACTIVE_ATTEMPTS",
    )
    management = assert_ok(lecturer.client.get(_management_path(seeded["courseId"])))
    disabled = assert_ok(
        _put_config(lecturer, seeded["courseId"], version=management["version"], enabled=False)
    )
    assert disabled["enabled"] is False
    # 幂等重放先于当前状态检查，关闭测验不改变首次开始结果。
    assert (
        assert_ok(_start(employee, seeded["courseId"], "active-start"), status_code=201) == started
    )
    assert_error(_save(employee, attempt_id, 0, []), 409, "QUIZ_NOT_ENABLED")
    assert_ok(_put_config(lecturer, seeded["courseId"], version=disabled["version"], enabled=True))
    db.execute(
        text("UPDATE courses SET status='OFFLINE' WHERE id=:course_id"),
        {"course_id": seeded["courseId"]},
    )
    db.commit()
    assert_error(_save(employee, attempt_id, 0, []), 409, "COURSE_NOT_PUBLISHED")


def test_statistics_scope_filters_and_summary_with_detail_pagination(
    actors: ActorFactory, db: Session
) -> None:
    lecturer_a = actors.login(LECTURER_A)
    lecturer_b = actors.login(LECTURER_B)
    admin = actors.login(ADMIN)
    employee = actors.login(EMPLOYEE)
    course_a = _seed_quiz_course(db, owner=LECTURER_A, title="统计课程甲")
    _seed_question(db, course_a["quizId"], score=100)
    course_b = _seed_quiz_course(db, owner=LECTURER_B, title="统计课程乙")
    _seed_question(db, course_b["quizId"], score=100)

    _complete_attempt(lecturer_a, course_a["courseId"], option_index=1, key="a1")
    _complete_attempt(lecturer_a, course_a["courseId"], option_index=0, key="a2")
    _complete_attempt(lecturer_b, course_a["courseId"], option_index=0, key="b1")
    _complete_attempt(lecturer_a, course_b["courseId"], option_index=1, key="a3")
    # 未提交 attempt 不进入汇总或明细分页。
    assert_ok(_start(lecturer_b, course_a["courseId"], "unsubmitted"), status_code=201)

    url = "/api/v1/management/quiz-statistics"
    page_one = assert_ok(
        lecturer_a.client.get(
            url, params={"courseId": course_a["courseId"], "sort": "attemptCount", "pageSize": 1}
        )
    )
    page_two = assert_ok(
        lecturer_a.client.get(
            url,
            params={
                "courseId": course_a["courseId"],
                "sort": "attemptCount",
                "page": 2,
                "pageSize": 1,
            },
        )
    )
    for page in (page_one, page_two):
        assert page["participantCount"] == 2 and page["attemptCount"] == 3
        assert page["averageScore"] == 33.3 and page["total"] == 2 and page["totalPages"] == 2
        assert [item["count"] for item in page["scoreDistribution"]] == [2, 0, 1]
        assert len(page["items"]) == 1
    assert page_one["items"][0]["learner"]["id"] == lecturer_a.user_id
    assert page_one["items"][0]["attemptCount"] == 2
    assert page_two["items"][0]["learner"]["id"] == lecturer_b.user_id

    all_stats = assert_ok(admin.client.get(url))
    assert all_stats["participantCount"] == 2 and all_stats["attemptCount"] == 4
    assert all_stats["averageScore"] == 50.0
    own_b = assert_ok(lecturer_b.client.get(url))
    assert own_b["attemptCount"] == 1 and own_b["items"][0]["latestScore"] == 100
    filtered = assert_ok(
        admin.client.get(
            url, params={"courseId": course_a["courseId"], "userId": lecturer_a.user_id}
        )
    )
    assert filtered["attemptCount"] == 2 and filtered["participantCount"] == 1
    by_quiz = assert_ok(admin.client.get(url, params={"quizId": course_b["quizId"]}))
    assert by_quiz["attemptCount"] == 1
    # 服务端按 Asia/Shanghai 日历日解释 dateFrom；“明天”必须取上海日期，否则非东八区宿主会落入今天。
    shanghai_tomorrow = datetime.now(ZoneInfo("Asia/Shanghai")).date() + timedelta(days=1)
    empty = assert_ok(
        admin.client.get(url, params={"dateFrom": shanghai_tomorrow.isoformat()})
    )
    assert empty["attemptCount"] == 0 and empty["averageScore"] is None
    assert empty["totalPages"] == 0
    assert_error(admin.client.get(url, params={"sort": "score"}), 400, "VALIDATION_ERROR")
    assert_error(admin.client.get(url, params={"pageSize": 101}), 400, "VALIDATION_ERROR")
    assert_error(employee.client.get(url), 403, "FORBIDDEN")


def test_statistics_average_score_uses_half_up(actors: ActorFactory, db: Session) -> None:
    admin = actors.login(ADMIN)
    employee = actors.login(EMPLOYEE)
    course = _seed_quiz_course(db)
    for sort_order in range(1, 5):
        _seed_question(db, course["quizId"], score=1, sort_order=sort_order)

    for attempt_index, score in enumerate((2, 2, 2, 3), start=1):
        key = f"half-up-{attempt_index}"
        started = assert_ok(_start(employee, course["courseId"], key), status_code=201)
        answers = [
            {
                "questionId": question["id"],
                "optionIds": [question["options"][1 if index < score else 0]["id"]],
            }
            for index, question in enumerate(started["questions"])
        ]
        saved = assert_ok(_save(employee, started["attemptId"], 0, answers))
        result = assert_ok(
            _submit(employee, started["attemptId"], saved["version"], f"{key}-submit")
        )
        _assert_learner_safe(started)
        _assert_learner_safe(result)

    statistics = assert_ok(admin.client.get("/api/v1/management/quiz-statistics"))
    assert statistics["attemptCount"] == 4
    assert statistics["averageScore"] == 2.3


def test_concurrent_start_and_submit_are_serialized(actors: ActorFactory, db: Session) -> None:
    employee = actors.login(EMPLOYEE)
    employee_two = actors.login(EMPLOYEE)
    seeded = _seed_quiz_course(db)
    question = _seed_question(db, seeded["quizId"])
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(
            pool.map(
                lambda item: _start(item[0], seeded["courseId"], item[1]),
                ((employee, "concurrent-a"), (employee_two, "concurrent-b")),
            )
        )
    assert sorted(response.status_code for response in responses) == [200, 201]
    payloads = [response.json()["data"] for response in responses]
    assert payloads[0]["attemptId"] == payloads[1]["attemptId"]
    assert table_count(db, "quiz_attempts") == 1
    attempt_id = payloads[0]["attemptId"]
    saved = assert_ok(
        _save(
            employee,
            attempt_id,
            0,
            [{"questionId": question["id"], "optionIds": [question["options"][1]["id"]]}],
        )
    )
    with ThreadPoolExecutor(max_workers=2) as pool:
        submitted = list(
            pool.map(
                lambda actor: _submit(actor, attempt_id, saved["version"], "concurrent-submit"),
                (employee, employee_two),
            )
        )
    assert all(response.status_code == 200 for response in submitted), [r.text for r in submitted]
    assert submitted[0].json()["data"] == submitted[1].json()["data"]
    assert table_count(db, "quiz_attempts") == 1
    assert table_count(db, "quiz_answers") == 1
