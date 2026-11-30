"""P0-14A 进度事件幂等、sequence、会话与事务测试。"""

from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi import FastAPI
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.security import utc_now
from app.services.learning_sessions import create_or_resume_session
from app.services.progress_events import (
    ProgressDecision,
    ProgressEventInput,
    ProgressPolicy,
    apply_progress_event,
)
from app.services.progress_repository import (
    apply_progress,
    ensure_progress,
    lock_course_summary,
    update_course_summary,
)
from app.services.session import AuthError, CurrentSession
from tests.test_courses_support import (
    EMPLOYEE,
    LECTURER_A,
    ActorFactory,
    actor_factory,
    build_application,
    isolated_database,
    isolated_engine,
    move_course_status,
    seed_category,
    seed_course,
    seed_curriculum,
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
    return build_application(database)


@pytest.fixture
def actors(application: FastAPI) -> Iterator[ActorFactory]:
    with actor_factory(application) as factory:
        yield factory


@pytest.fixture
def settings() -> Settings:
    return Settings(app_env="test", learning_session_ttl_seconds=1800)


class ForwardPolicy:
    def __init__(self, threshold: float = 0.9) -> None:
        self.threshold = threshold
        self.received_at: datetime | None = None

    def calculate(
        self,
        previous,
        event: ProgressEventInput,
        *,
        received_at: datetime,
        completion_threshold_ratio: float,
    ) -> ProgressDecision:
        self.received_at = received_at
        watched = previous.valid_watched_sec + event.watched_delta_sec
        return ProgressDecision(
            position_sec=event.position_sec,
            valid_delta_sec=event.watched_delta_sec,
            completed=watched
            >= Decimal(previous.duration_sec) * Decimal(str(completion_threshold_ratio)),
        )


def seed_published(db: Session) -> dict[str, str]:
    seeded = seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=seed_category(db, name="进度事件分类"),
        status="PUBLISHED",
    )
    return {"courseId": seeded["courseId"], "videoId": seeded["videoId"]}


def current_session(db: Session, employee: ActorFactory) -> CurrentSession:
    row = db.execute(
        text("SELECT id FROM sessions WHERE user_id = :user_id ORDER BY created_at DESC LIMIT 1"),
        {"user_id": employee.user_id},
    ).scalar_one()
    from app.models.session import AuthSession

    record = db.get(AuthSession, row)
    assert record is not None
    return CurrentSession(record=record, user=record.user, csrf_token=employee.csrf)


def create_session(
    db: Session,
    current: CurrentSession,
    settings: Settings,
    course_id: str,
    video_id: str,
    key: str | None = None,
):
    from app.schemas.learning_session import CreateLearningSessionRequest

    return create_or_resume_session(
        db,
        current,
        course_id,
        CreateLearningSessionRequest(sessionKey=uuid4(), videoId=video_id)
        if key is None
        else CreateLearningSessionRequest(sessionKey=key, videoId=video_id),
        settings,
    )


def event(
    session_id: str,
    sequence: int,
    *,
    event_id: str | None = None,
    position: str = "10",
    delta: str = "10",
) -> ProgressEventInput:
    return ProgressEventInput(
        event_id=event_id or str(uuid4()),
        session_id=session_id,
        sequence=sequence,
        position_sec=Decimal(position),
        watched_delta_sec=Decimal(delta),
        client_occurred_at=utc_now() - timedelta(days=1),
    )


def apply(
    db: Session,
    current: CurrentSession,
    course_id: str,
    video_id: str,
    value: ProgressEventInput,
    policy: ProgressPolicy,
):
    return apply_progress_event(
        db,
        user_id=current.user.id,
        course_id=course_id,
        video_id=video_id,
        event=value,
        policy=policy,
        completion_threshold_ratio=0.9,
    )


def test_applied_event_updates_progress_summary_and_snapshot(
    db: Session, actors: ActorFactory, settings: Settings
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_published(db)
    current = current_session(db, employee)
    session = create_session(db, current, settings, seeded["courseId"], seeded["videoId"])
    value = event(session.sessionId, 1)
    policy = ForwardPolicy()

    result = apply(db, current, seeded["courseId"], seeded["videoId"], value, policy)

    assert result.processingResult == "APPLIED"
    assert result.lastSequence == 1 and result.nextSequence == 2
    assert result.progressVersion == 1
    assert result.validWatchedSec == 10
    assert policy.received_at is not None
    assert table_count(db, "progress_events") == 1
    assert table_count(db, "course_learning_records") == 1
    assert (
        db.execute(text("SELECT status FROM course_learning_records")).scalar_one() == "IN_PROGRESS"
    )


def test_duplicate_event_returns_first_snapshot_without_reaccumulation(
    db: Session, actors: ActorFactory, settings: Settings
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_published(db)
    current = current_session(db, employee)
    session = create_session(db, current, settings, seeded["courseId"], seeded["videoId"])
    value = event(session.sessionId, 1)
    first = apply(db, current, seeded["courseId"], seeded["videoId"], value, ForwardPolicy())
    duplicate = apply(db, current, seeded["courseId"], seeded["videoId"], value, ForwardPolicy())

    assert duplicate == first
    assert table_count(db, "progress_events") == 1
    assert db.execute(text("SELECT valid_watched_sec, version FROM video_progress")).one() == (
        Decimal("10.00"),
        1,
    )


def test_stale_event_is_recorded_once_and_does_not_change_progress(
    db: Session, actors: ActorFactory, settings: Settings
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_published(db)
    current = current_session(db, employee)
    session = create_session(db, current, settings, seeded["courseId"], seeded["videoId"])
    apply(
        db,
        current,
        seeded["courseId"],
        seeded["videoId"],
        event(session.sessionId, 1),
        ForwardPolicy(),
    )
    stale = event(session.sessionId, 0)

    first = apply(db, current, seeded["courseId"], seeded["videoId"], stale, ForwardPolicy())
    duplicate = apply(db, current, seeded["courseId"], seeded["videoId"], stale, ForwardPolicy())

    assert first.processingResult == "STALE"
    assert first.lastSequence == 1 and first.nextSequence == 2
    assert first.progressVersion == 1
    assert duplicate == first
    assert table_count(db, "progress_events") == 2
    assert db.execute(text("SELECT valid_watched_sec, version FROM video_progress")).one() == (
        Decimal("10.00"),
        1,
    )


def test_future_sequence_returns_conflict_without_event_row(
    db: Session, actors: ActorFactory, settings: Settings
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_published(db)
    current = current_session(db, employee)
    session = create_session(db, current, settings, seeded["courseId"], seeded["videoId"])

    with pytest.raises(AuthError) as captured:
        apply(
            db,
            current,
            seeded["courseId"],
            seeded["videoId"],
            event(session.sessionId, 2),
            ForwardPolicy(),
        )
    assert captured.value.code == "SEQUENCE_CONFLICT"
    assert captured.value.data == {"nextSequence": 1}
    assert table_count(db, "progress_events") == 0


def test_superseded_session_rejects_new_event(
    db: Session, actors: ActorFactory, settings: Settings
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_published(db)
    current = current_session(db, employee)
    first = create_session(db, current, settings, seeded["courseId"], seeded["videoId"])
    apply(
        db,
        current,
        seeded["courseId"],
        seeded["videoId"],
        event(first.sessionId, 1),
        ForwardPolicy(),
    )
    second = create_session(db, current, settings, seeded["courseId"], seeded["videoId"])

    with pytest.raises(AuthError) as captured:
        apply(
            db,
            current,
            seeded["courseId"],
            seeded["videoId"],
            event(first.sessionId, 2),
            ForwardPolicy(),
        )
    assert captured.value.code == "SESSION_SUPERSEDED"
    resumed = apply(
        db,
        current,
        seeded["courseId"],
        seeded["videoId"],
        event(second.sessionId, 2),
        ForwardPolicy(),
    )
    assert resumed.lastSequence == 2 and resumed.nextSequence == 3


def test_completed_status_does_not_regress_on_replay(
    db: Session, actors: ActorFactory, settings: Settings
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_published(db)
    current = current_session(db, employee)
    session = create_session(db, current, settings, seeded["courseId"], seeded["videoId"])
    completed = apply(
        db,
        current,
        seeded["courseId"],
        seeded["videoId"],
        event(session.sessionId, 1, position="600", delta="600"),
        ForwardPolicy(),
    )
    replayed = apply(
        db,
        current,
        seeded["courseId"],
        seeded["videoId"],
        event(session.sessionId, 2, position="0", delta="10"),
        ForwardPolicy(),
    )

    assert completed.completed is True
    assert replayed.completed is True
    assert replayed.validWatchedSec == 610


def test_concurrent_same_sequence_is_serialized(
    db: Session, database: sessionmaker[Session], actors: ActorFactory, settings: Settings
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_published(db)
    current = current_session(db, employee)
    session = create_session(db, current, settings, seeded["courseId"], seeded["videoId"])
    first_event = event(session.sessionId, 1, event_id=str(uuid4()))
    second_event = event(session.sessionId, 1, event_id=str(uuid4()))

    def worker(value: ProgressEventInput) -> str:
        with database() as thread_db:
            return apply(
                thread_db,
                current,
                seeded["courseId"],
                seeded["videoId"],
                value,
                ForwardPolicy(),
            ).processingResult

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(worker, [first_event, second_event]))
    assert sorted(results) == ["APPLIED", "STALE"]
    assert table_count(db, "progress_events") == 2
    assert db.execute(text("SELECT last_sequence, version FROM video_progress")).one() == (1, 1)


def test_accepted_progress_renews_learning_session_ttl(
    db: Session, actors: ActorFactory, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    employee = actors.login(EMPLOYEE)
    seeded = seed_published(db)
    current = current_session(db, employee)
    base = utc_now()
    monkeypatch.setattr("app.services.learning_sessions.utc_now", lambda: base)
    session = create_session(db, current, settings, seeded["courseId"], seeded["videoId"])
    received = base + timedelta(seconds=1700)
    monkeypatch.setattr("app.services.progress_events.utc_now", lambda: received)

    apply(
        db,
        current,
        seeded["courseId"],
        seeded["videoId"],
        event(session.sessionId, 1),
        ForwardPolicy(),
    )

    row = db.execute(
        text("SELECT last_activity_at, expires_at FROM learning_sessions WHERE id=:id"),
        {"id": session.sessionId},
    ).one()
    assert row[0] == received
    assert row[1] == received + timedelta(seconds=settings.learning_session_ttl_seconds)


def test_course_summary_lock_serializes_cross_video_completion(
    db: Session, database: sessionmaker[Session], actors: ActorFactory
) -> None:
    employee = actors.login(EMPLOYEE)
    lecturer_id = user_id_of(db, LECTURER_A)
    seeded = seed_course(
        db,
        lecturer_id=lecturer_id,
        category_id=seed_category(db, name="并发汇总分类"),
        with_curriculum=True,
    )
    second = seed_curriculum(db, course_id=seeded["courseId"], chapter_sort_order=2)
    move_course_status(db, course_id=seeded["courseId"], status="PUBLISHED")
    video_ids = [seeded["videoId"], second["videoId"]]
    now = utc_now()

    def worker(video_id: str) -> None:
        with database() as thread_db:
            lock_course_summary(
                thread_db,
                user_id=employee.user_id,
                course_id=seeded["courseId"],
                now=now,
            )
            state = ensure_progress(
                thread_db,
                user_id=employee.user_id,
                course_id=seeded["courseId"],
                video_id=video_id,
                duration_sec=600,
                now=now,
            )
            apply_progress(
                thread_db,
                state,
                position_sec=600,
                valid_watched_sec=600,
                completed=True,
                sequence=1,
                received_at=now,
            )
            update_course_summary(
                thread_db,
                user_id=employee.user_id,
                course_id=seeded["courseId"],
                received_at=now,
            )
            thread_db.commit()

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(worker, video_ids))
    db.rollback()
    assert (
        db.execute(text("SELECT status FROM course_learning_records")).scalar_one() == "COMPLETED"
    )
    assert (
        db.execute(
            text("SELECT COUNT(*) FROM video_progress WHERE status='COMPLETED'")
        ).scalar_one()
        == 2
    )
