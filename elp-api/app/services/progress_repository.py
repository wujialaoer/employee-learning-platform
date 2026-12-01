"""进度事件的事务仓储与响应快照读取。"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models.progress import ProgressEvent


@dataclass(frozen=True)
class ProgressState:
    id: str
    position_sec: Decimal
    duration_sec: int
    valid_watched_sec: Decimal
    status: str
    completed_at: datetime | None
    last_sequence: int
    last_watched_at: datetime
    version: int
    updated_at: datetime


def lock_course_summary(
    db: Session,
    *,
    user_id: str,
    course_id: str,
    now: datetime,
) -> None:
    """Create/lock the course summary before any video progress row is touched.

    All progress writers for one user/course take this lock first.  The locking
    read also starts from the latest committed row rather than a REPEATABLE READ
    snapshot established before waiting for another video's transaction.
    """
    record_id = str(uuid4())
    db.execute(
        text(
            "INSERT INTO course_learning_records"
            " (id, user_id, course_id, status, started_at, last_learned_at, completed_at,"
            "  version, created_at, updated_at)"
            " VALUES (:id, :user_id, :course_id, 'NOT_STARTED', NULL, NULL, NULL, 0,"
            "         :now, :now)"
            " ON DUPLICATE KEY UPDATE id = id"
        ),
        {
            "id": record_id,
            "user_id": user_id,
            "course_id": course_id,
            "now": now,
        },
    )
    db.execute(
        text(
            "SELECT id FROM course_learning_records"
            " WHERE user_id=:user_id AND course_id=:course_id FOR UPDATE"
        ),
        {"user_id": user_id, "course_id": course_id},
    ).scalar_one()


def ensure_progress(
    db: Session,
    *,
    user_id: str,
    course_id: str,
    video_id: str,
    duration_sec: int,
    now: datetime,
    watched_since: datetime | None = None,
) -> ProgressState:
    progress_id = str(uuid4())
    db.execute(
        text(
            "INSERT IGNORE INTO video_progress"
            " (id, user_id, course_id, video_id, position_sec, duration_sec, valid_watched_sec,"
            "  status, completed_at, last_sequence, last_watched_at, version, created_at,"
            "  updated_at)"
            " VALUES (:id, :user_id, :course_id, :video_id, 0, :duration, 0, 'NOT_STARTED',"
            "         NULL, 0, :watched_since, 0, :now, :now)"
        ),
        {
            "id": progress_id,
            "user_id": user_id,
            "course_id": course_id,
            "video_id": video_id,
            "duration": duration_sec,
            "watched_since": watched_since or now,
            "now": now,
        },
    )
    row = (
        db.execute(
            text(
                "SELECT id, position_sec, duration_sec, valid_watched_sec, status, completed_at,"
                " last_sequence, last_watched_at, version, updated_at FROM video_progress"
                " WHERE user_id = :user_id AND course_id = :course_id AND video_id = :video_id"
                " FOR UPDATE"
            ),
            {"user_id": user_id, "course_id": course_id, "video_id": video_id},
        )
        .mappings()
        .one()
    )
    return ProgressState(
        id=str(row["id"]),
        position_sec=Decimal(str(row["position_sec"])),
        duration_sec=int(row["duration_sec"]),
        valid_watched_sec=Decimal(str(row["valid_watched_sec"])),
        status=str(row["status"]),
        completed_at=row["completed_at"],
        last_sequence=int(row["last_sequence"]),
        last_watched_at=row["last_watched_at"],
        version=int(row["version"]),
        updated_at=row["updated_at"],
    )


def event_by_id(db: Session, event_id: str) -> ProgressEvent | None:
    return db.scalar(select(ProgressEvent).where(ProgressEvent.event_id == event_id))


def response_snapshot(db: Session, event_id: str) -> dict[str, object] | None:
    value = db.execute(
        text(
            "SELECT detail_json FROM operation_logs"
            " WHERE target_type = 'progress_event' AND target_id = :event_id"
            "   AND action IN ('PROGRESS_EVENT_APPLIED', 'PROGRESS_EVENT_STALE')"
            " ORDER BY created_at DESC LIMIT 1"
        ),
        {"event_id": event_id},
    ).scalar_one_or_none()
    if value is None:
        return None
    snapshot = json.loads(str(value))
    return snapshot if isinstance(snapshot, dict) else None


def append_event(
    db: Session,
    *,
    event_id: str,
    session_id: str,
    user_id: str,
    course_id: str,
    video_id: str,
    sequence: int,
    position_sec: Decimal,
    watched_delta_sec: Decimal,
    client_occurred_at: datetime,
    received_at: datetime,
    processing_result: str,
) -> None:
    db.add(
        ProgressEvent(
            event_id=event_id,
            session_id=session_id,
            user_id=user_id,
            course_id=course_id,
            video_id=video_id,
            sequence=sequence,
            position_sec=position_sec,
            watched_delta_sec=watched_delta_sec,
            client_occurred_at=client_occurred_at,
            received_at=received_at,
            processing_result=processing_result,
        )
    )


def apply_progress(
    db: Session,
    state: ProgressState,
    *,
    position_sec: Decimal,
    valid_watched_sec: Decimal,
    completed: bool,
    sequence: int,
    received_at: datetime,
) -> ProgressState:
    status = "COMPLETED" if completed or state.status == "COMPLETED" else "IN_PROGRESS"
    completed_at = state.completed_at
    if status == "COMPLETED" and completed_at is None:
        completed_at = received_at
    db.execute(
        text(
            "UPDATE video_progress SET position_sec = :position, valid_watched_sec = :watched,"
            " status = :status, completed_at = :completed_at, last_sequence = :sequence,"
            " last_watched_at = :received_at, version = version + 1, updated_at = :received_at"
            " WHERE id = :id"
        ),
        {
            "id": state.id,
            "position": position_sec,
            "watched": valid_watched_sec,
            "status": status,
            "completed_at": completed_at,
            "sequence": sequence,
            "received_at": received_at,
        },
    )
    return ProgressState(
        id=state.id,
        position_sec=position_sec,
        duration_sec=state.duration_sec,
        valid_watched_sec=valid_watched_sec,
        status=status,
        completed_at=completed_at,
        last_sequence=sequence,
        last_watched_at=received_at,
        version=state.version + 1,
        updated_at=received_at,
    )


def update_course_summary(
    db: Session,
    *,
    user_id: str,
    course_id: str,
    received_at: datetime,
) -> None:
    lock_course_summary(db, user_id=user_id, course_id=course_id, now=received_at)
    # These are locking/current reads: a transaction that waited for the summary
    # row must count the other video's newly committed completion, not its older
    # REPEATABLE READ snapshot.
    total_rows = db.execute(
        text(
            "SELECT v.id FROM course_chapters ch JOIN videos v ON v.chapter_id = ch.id"
            " WHERE ch.course_id = :course_id AND ch.enabled = 1 AND v.enabled = 1"
            "   AND v.status = 'READY' FOR UPDATE"
        ),
        {"course_id": course_id},
    ).scalars().all()
    progress_statuses = db.execute(
        text(
            "SELECT vp.status FROM video_progress vp"
            " JOIN videos v ON v.id = vp.video_id"
            " JOIN course_chapters ch ON ch.id = v.chapter_id"
            " WHERE vp.user_id = :user_id AND vp.course_id = :course_id"
            "   AND ch.course_id = :course_id AND ch.enabled = 1 AND v.enabled = 1"
            "   AND v.status = 'READY' FOR UPDATE"
        ),
        {"user_id": user_id, "course_id": course_id},
    ).scalars().all()
    total = len(total_rows)
    completed = sum(status == "COMPLETED" for status in progress_statuses)
    status = "COMPLETED" if total > 0 and completed >= total else "IN_PROGRESS"
    db.execute(
        text(
            "UPDATE course_learning_records SET status = :status,"
            " started_at = COALESCE(started_at, :now),"
            " last_learned_at = GREATEST(COALESCE(last_learned_at, :now), :now),"
            " completed_at = CASE WHEN :status = 'COMPLETED'"
            "                     THEN COALESCE(completed_at, :now) ELSE NULL END,"
            " version = version + 1, updated_at = :now"
            " WHERE user_id = :user_id AND course_id = :course_id"
        ),
        {
            "user_id": user_id,
            "course_id": course_id,
            "status": status,
            "now": received_at,
        },
    )
