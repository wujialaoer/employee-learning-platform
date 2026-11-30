"""P0-14C 进度查询/保存 HTTP 契约测试。"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta
from typing import Any
from uuid import uuid4

import pytest
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.api.v1 import progress
from app.core.security import utc_now
from tests.test_courses_support import (
    ADMIN,
    EMPLOYEE,
    LECTURER_A,
    LECTURER_B,
    ActorFactory,
    actor_factory,
    anonymous_client,
    build_application,
    isolated_database,
    isolated_engine,
    move_course_status,
    seed_category,
    seed_course,
    table_count,
    user_id_of,
)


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
    app = build_application(database)
    app.include_router(progress.router, prefix="/api/v1")
    return app


@pytest.fixture
def actors(application: FastAPI) -> Iterator[ActorFactory]:
    with actor_factory(application) as factory:
        yield factory


def seed_progress_course(db: Session) -> dict[str, Any]:
    return seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=seed_category(db, name=f"进度 API 分类-{uuid4()}"),
        status="PUBLISHED",
    )


def progress_url(course_id: str, video_id: str) -> str:
    return f"/api/v1/courses/{course_id}/videos/{video_id}/progress"


def create_learning_session(actor: ActorFactory, course_id: str, video_id: str, key=None):
    return actor.client.post(
        f"/api/v1/courses/{course_id}/learning-sessions",
        json={"sessionKey": str(key or uuid4()), "videoId": video_id},
        headers=actor.headers(),
    )


def event_payload(
    session_id: str,
    sequence: int,
    *,
    position: float = 10,
    delta: float = 10,
    event_id: str | None = None,
) -> dict[str, Any]:
    return {
        "sessionId": session_id,
        "eventId": str(event_id or uuid4()),
        "sequence": sequence,
        "positionSec": position,
        "watchedDeltaSec": delta,
        "clientOccurredAt": utc_now().isoformat(),
    }


def assert_error(response: Any, status: int, code: str) -> dict[str, Any]:
    assert response.status_code == status, response.text
    body = response.json()
    assert body["code"] == code
    return body


def assert_no_percentage(value: Any) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            assert not any(marker in key.lower() for marker in ("percent", "completionrate"))
            assert_no_percentage(child)
    elif isinstance(value, list):
        for child in value:
            assert_no_percentage(child)


def test_query_without_record_returns_not_started(db: Session, actors: ActorFactory) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_progress_course(db)
    response = employee.client.get(progress_url(seeded["courseId"], seeded["videoId"]))
    assert response.status_code == 200, response.text
    assert response.json()["data"] == {
        "videoId": seeded["videoId"],
        "status": "NOT_STARTED",
        "positionSec": 0,
        "durationSec": 600,
        "validWatchedSec": 0,
        "completed": False,
        "lastSequence": 0,
        "nextSequence": 1,
        "progressVersion": 0,
        "updatedAt": None,
    }
    assert_no_percentage(response.json())


def test_save_and_query_return_consistent_sequence_and_version(
    db: Session, actors: ActorFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_progress_course(db)
    session_response = create_learning_session(employee, seeded["courseId"], seeded["videoId"])
    assert session_response.status_code == 200, session_response.text
    session_id = session_response.json()["data"]["sessionId"]
    now = utc_now() + timedelta(seconds=30)
    monkeypatch.setattr("app.services.progress_events.utc_now", lambda: now)
    # 首事件以接收时间为基准（D-045 High-3）：静置时间不折算有效观看，首事件 valid=0。
    payload = event_payload(session_id, 1, position=30, delta=30)
    saved = employee.client.put(
        progress_url(seeded["courseId"], seeded["videoId"]),
        json=payload,
        headers=employee.headers(),
    )
    assert saved.status_code == 200, saved.text
    data = saved.json()["data"]
    assert data["processingResult"] == "APPLIED"
    assert data["lastSequence"] == 1 and data["nextSequence"] == 2
    assert data["progressVersion"] == 1
    assert data["validWatchedSec"] == 0
    now += timedelta(seconds=30)
    second = employee.client.put(
        progress_url(seeded["courseId"], seeded["videoId"]),
        json=event_payload(session_id, 2, position=60, delta=30),
        headers=employee.headers(),
    )
    assert second.status_code == 200, second.text
    data = second.json()["data"]
    assert data["validWatchedSec"] == 30
    queried = employee.client.get(progress_url(seeded["courseId"], seeded["videoId"]))
    assert queried.status_code == 200
    assert "processingResult" not in queried.json()["data"]
    assert queried.json()["data"]["nextSequence"] == 3
    assert queried.json()["data"]["progressVersion"] == 2
    assert_no_percentage(saved.json())
    assert_no_percentage(queried.json())


def test_short_video_completes_after_zero_delta_seed_and_first_ended_event(
    db: Session, actors: ActorFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=seed_category(db, name=f"短视频进度分类-{uuid4()}"),
        status="DRAFT",
        with_curriculum=True,
        video_status="PROCESSING",
    )
    db.execute(
        text(
            "UPDATE videos SET status = 'READY', duration_sec = 10, width = 640,"
            " height = 360 WHERE id = :video_id"
        ),
        {"video_id": seeded["videoId"]},
    )
    db.commit()
    move_course_status(db, course_id=seeded["courseId"], status="PUBLISHED")
    session_id = create_learning_session(
        employee, seeded["courseId"], seeded["videoId"]
    ).json()["data"]["sessionId"]
    clock = [utc_now() + timedelta(seconds=30)]
    monkeypatch.setattr("app.services.progress_events.utc_now", lambda: clock[0])
    url = progress_url(seeded["courseId"], seeded["videoId"])

    seed = employee.client.put(
        url,
        json=event_payload(session_id, 1, position=0, delta=0),
        headers=employee.headers(),
    )
    assert seed.status_code == 200, seed.text
    assert seed.json()["data"]["validWatchedSec"] == 0
    assert seed.json()["data"]["completed"] is False

    clock[0] += timedelta(seconds=10)
    ended = employee.client.put(
        url,
        json=event_payload(session_id, 2, position=10, delta=10),
        headers=employee.headers(),
    )
    assert ended.status_code == 200, ended.text
    data = ended.json()["data"]
    assert data["processingResult"] == "APPLIED"
    assert data["validWatchedSec"] == 10
    assert data["completed"] is True
    assert data["lastSequence"] == 2 and data["nextSequence"] == 3


def test_fractional_position_rounding_is_clamped_but_large_overrun_is_rejected(
    db: Session, actors: ActorFactory
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_progress_course(db)
    session_id = create_learning_session(
        employee, seeded["courseId"], seeded["videoId"]
    ).json()["data"]["sessionId"]
    url = progress_url(seeded["courseId"], seeded["videoId"])

    accepted = employee.client.put(
        url,
        json=event_payload(session_id, 1, position=600.5, delta=0),
        headers=employee.headers(),
    )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["data"]["positionSec"] == 600
    assert_error(
        employee.client.put(
            url,
            json=event_payload(session_id, 2, position=602, delta=0),
            headers=employee.headers(),
        ),
        400,
        "INVALID_REQUEST",
    )


def test_duplicate_stale_and_ahead_events(
    db: Session, actors: ActorFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_progress_course(db)
    session_id = create_learning_session(employee, seeded["courseId"], seeded["videoId"]).json()[
        "data"
    ]["sessionId"]
    clock = [utc_now() + timedelta(seconds=30)]
    monkeypatch.setattr("app.services.progress_events.utc_now", lambda: clock[0])
    url = progress_url(seeded["courseId"], seeded["videoId"])
    first_payload = event_payload(session_id, 1, position=10, delta=10)
    first = employee.client.put(url, json=first_payload, headers=employee.headers())
    assert first.status_code == 200
    duplicate = employee.client.put(url, json=first_payload, headers=employee.headers())
    assert duplicate.json()["data"] == first.json()["data"]
    clock[0] += timedelta(seconds=10)
    ahead = employee.client.put(url, json=event_payload(session_id, 3), headers=employee.headers())
    body = assert_error(ahead, 409, "SEQUENCE_CONFLICT")
    assert body["data"]["nextSequence"] == 2
    assert table_count(db, "progress_events") == 1
    second = employee.client.put(
        url, json=event_payload(session_id, 2, position=20, delta=10), headers=employee.headers()
    )
    assert second.status_code == 200
    clock[0] += timedelta(seconds=10)
    stale_payload = event_payload(session_id, 1, position=30, delta=30)
    stale = employee.client.put(url, json=stale_payload, headers=employee.headers())
    assert stale.status_code == 200, stale.text
    assert stale.json()["data"]["processingResult"] == "STALE"
    assert stale.json()["data"]["progressVersion"] == 2
    assert stale.json()["data"]["positionSec"] == 20
    assert table_count(db, "progress_events") == 3
    duplicate_stale = employee.client.put(
        url,
        json=stale_payload,
        headers=employee.headers(),
    )
    assert duplicate_stale.status_code == 200
    assert duplicate_stale.json()["data"] == stale.json()["data"]
    assert table_count(db, "progress_events") == 3


def test_superseded_session_rejected_without_overwriting_progress(
    db: Session, actors: ActorFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_progress_course(db)
    first_session = create_learning_session(employee, seeded["courseId"], seeded["videoId"]).json()[
        "data"
    ]["sessionId"]
    now = utc_now() + timedelta(seconds=30)
    monkeypatch.setattr("app.services.progress_events.utc_now", lambda: now)
    url = progress_url(seeded["courseId"], seeded["videoId"])
    assert (
        employee.client.put(
            url, json=event_payload(first_session, 1), headers=employee.headers()
        ).status_code
        == 200
    )
    second_session = create_learning_session(
        employee, seeded["courseId"], seeded["videoId"]
    ).json()["data"]["sessionId"]
    assert second_session != first_session
    assert_error(
        employee.client.put(
            url, json=event_payload(first_session, 2, position=20), headers=employee.headers()
        ),
        409,
        "SESSION_SUPERSEDED",
    )
    current = employee.client.get(url).json()["data"]
    assert current["lastSequence"] == 1 and current["nextSequence"] == 2
    resumed = employee.client.put(
        url, json=event_payload(second_session, 2, position=20), headers=employee.headers()
    )
    assert resumed.status_code == 200, resumed.text


def test_completion_threshold_no_regression_and_repeated_watch(
    db: Session, actors: ActorFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_progress_course(db)
    session_id = create_learning_session(employee, seeded["courseId"], seeded["videoId"]).json()[
        "data"
    ]["sessionId"]
    clock = [utc_now() + timedelta(seconds=600)]
    monkeypatch.setattr("app.services.progress_events.utc_now", lambda: clock[0])
    url = progress_url(seeded["courseId"], seeded["videoId"])
    # 首事件 valid=0（D-045 High-3）：从位置 0 起步，随后按相邻接收时间累计。
    first = employee.client.put(
        url,
        json=event_payload(session_id, 1, position=0, delta=0),
        headers=employee.headers(),
    )
    assert first.status_code == 200
    assert first.json()["data"]["validWatchedSec"] == 0
    for sequence, position in ((2, 200), (3, 400), (4, 600)):
        clock[0] += timedelta(seconds=200)
        step = employee.client.put(
            url,
            json=event_payload(session_id, sequence, position=position, delta=200),
            headers=employee.headers(),
        )
        assert step.status_code == 200, step.text
    completed = step
    assert completed.json()["data"]["completed"] is True
    db.rollback()
    completed_at = db.execute(text("SELECT completed_at FROM video_progress")).scalar_one()
    clock[0] += timedelta(seconds=60)
    seek = employee.client.put(
        url,
        json=event_payload(session_id, 5, position=0, delta=0),
        headers=employee.headers(),
    )
    assert seek.json()["data"]["completed"] is True
    clock[0] += timedelta(seconds=60)
    repeated = employee.client.put(
        url,
        json=event_payload(session_id, 6, position=60, delta=60),
        headers=employee.headers(),
    )
    data = repeated.json()["data"]
    assert data["completed"] is True
    assert data["validWatchedSec"] == 660
    db.rollback()
    assert db.execute(text("SELECT completed_at FROM video_progress")).scalar_one() == completed_at


def test_dto_rejects_client_controlled_fields_and_invalid_values(
    db: Session, actors: ActorFactory
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_progress_course(db)
    session_id = create_learning_session(employee, seeded["courseId"], seeded["videoId"]).json()[
        "data"
    ]["sessionId"]
    url = progress_url(seeded["courseId"], seeded["videoId"])
    for field, value in (("completed", True), ("durationSec", 1), ("syncStatus", "SYNCED")):
        body = assert_error(
            employee.client.put(
                url,
                json={**event_payload(session_id, 1), field: value},
                headers=employee.headers(),
            ),
            400,
            "VALIDATION_ERROR",
        )
        assert body["errors"]
    assert_error(
        employee.client.put(
            url,
            json=event_payload(session_id, 1, position=602),
            headers=employee.headers(),
        ),
        400,
        "INVALID_REQUEST",
    )
    assert_error(
        employee.client.put(
            url,
            json=event_payload(session_id, 1, delta=-1),
            headers=employee.headers(),
        ),
        400,
        "VALIDATION_ERROR",
    )


def test_user_and_course_video_isolation(db: Session, actors: ActorFactory) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_progress_course(db)
    session_id = create_learning_session(employee, seeded["courseId"], seeded["videoId"]).json()[
        "data"
    ]["sessionId"]
    employee_payload = event_payload(session_id, 1)
    saved = employee.client.put(
        progress_url(seeded["courseId"], seeded["videoId"]),
        json=employee_payload,
        headers=employee.headers(),
    )
    assert saved.status_code == 200, saved.text
    db.execute(
        text(
            "INSERT INTO user_roles (user_id,role_id)"
            " SELECT :user_id,id FROM roles WHERE code='employee'"
        ),
        {"user_id": user_id_of(db, LECTURER_B)},
    )
    db.commit()
    other = actors.login(LECTURER_B)
    initial = other.client.get(progress_url(seeded["courseId"], seeded["videoId"]))
    assert initial.json()["data"]["status"] == "NOT_STARTED"
    other_session = create_learning_session(
        other, seeded["courseId"], seeded["videoId"]
    ).json()["data"]["sessionId"]
    assert_error(
        other.client.put(
            progress_url(seeded["courseId"], seeded["videoId"]),
            json={**employee_payload, "sessionId": other_session},
            headers=other.headers(),
        ),
        409,
        "INVALID_REQUEST",
    )
    assert table_count(db, "progress_events") == 1
    assert_error(
        other.client.get(progress_url(str(uuid4()), seeded["videoId"])),
        404,
        "COURSE_NOT_FOUND",
    )
    assert_error(
        other.client.get(progress_url(seeded["courseId"], str(uuid4()))),
        404,
        "NOT_FOUND",
    )
    assert_error(
        actors.login(ADMIN).client.get(progress_url(seeded["courseId"], seeded["videoId"])),
        403,
        "FORBIDDEN",
    )


def test_progress_requires_authentication(application: FastAPI, db: Session) -> None:
    seeded = seed_progress_course(db)
    with anonymous_client(application) as client:
        response = client.get(progress_url(seeded["courseId"], seeded["videoId"]))
    assert_error(response, 401, "UNAUTHENTICATED")
