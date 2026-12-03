"""进度查询、保存与学习策略编排。"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal, cast

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.schemas.progress import SaveVideoProgressRequest, VideoProgressData, VideoProgressSaveData
from app.services.progress_events import ProgressDecision, ProgressEventInput, apply_progress_event
from app.services.progress_policy import calculate_progress
from app.services.progress_repository import ProgressState
from app.services.session import AuthError, CurrentSession
from app.services.video_access import learning_video


class ServerProgressPolicy:
    def calculate(
        self,
        previous: ProgressState,
        event: ProgressEventInput,
        *,
        received_at: datetime,
        completion_threshold_ratio: float,
    ) -> ProgressDecision:
        return calculate_progress(
            previous,
            event,
            received_at=received_at,
            completion_threshold_ratio=completion_threshold_ratio,
        )


def get_video_progress(
    db: Session, current: CurrentSession, course_id: str, video_id: str
) -> VideoProgressData:
    video = learning_video(db, current, course_id, video_id)
    duration_sec = cast(int, video.duration_sec)
    row = (
        db.execute(
            text(
                "SELECT status, position_sec, valid_watched_sec, last_sequence, version, updated_at"
                " FROM video_progress WHERE user_id=:user_id AND course_id=:course_id"
                " AND video_id=:video_id"
            ),
            {"user_id": current.user.id, "course_id": course_id, "video_id": video_id},
        )
        .mappings()
        .first()
    )
    if row is None:
        return VideoProgressData(
            videoId=video_id,
            status="NOT_STARTED",
            positionSec=0,
            durationSec=duration_sec,
            validWatchedSec=0,
            completed=False,
            lastSequence=0,
            nextSequence=1,
            progressVersion=0,
            updatedAt=None,
        )
    return _progress_data(video_id, duration_sec, dict(row))


def save_video_progress(
    db: Session,
    current: CurrentSession,
    course_id: str,
    video_id: str,
    payload: SaveVideoProgressRequest,
    settings: Settings,
    request_id: str = "",
) -> VideoProgressSaveData:
    learning_video(db, current, course_id, video_id)
    event = ProgressEventInput(
        event_id=payload.eventId,
        session_id=payload.sessionId,
        sequence=payload.sequence,
        position_sec=payload.positionSec,
        watched_delta_sec=payload.watchedDeltaSec,
        client_occurred_at=_naive_utc(payload.clientOccurredAt),
    )
    result = apply_progress_event(
        db,
        user_id=current.user.id,
        course_id=course_id,
        video_id=video_id,
        event=event,
        policy=ServerProgressPolicy(),
        completion_threshold_ratio=settings.learning_completion_threshold_ratio,
        session_ttl_seconds=settings.learning_session_ttl_seconds,
        request_id=request_id,
    )
    return VideoProgressSaveData(
        videoId=result.videoId,
        status=result.status,
        positionSec=result.positionSec,
        durationSec=result.durationSec,
        validWatchedSec=result.validWatchedSec,
        completed=result.completed,
        lastSequence=result.lastSequence,
        nextSequence=result.nextSequence,
        processingResult=result.processingResult,
        progressVersion=result.progressVersion,
        updatedAt=result.updatedAt,
    )


def _progress_data(video_id: str, duration_sec: int, row: Mapping[str, Any]) -> VideoProgressData:
    status = str(row["status"])
    position = Decimal(str(row["position_sec"]))
    watched = Decimal(str(row["valid_watched_sec"]))
    sequence = int(str(row["last_sequence"]))
    updated_at = row["updated_at"]
    if not isinstance(updated_at, datetime):
        raise AuthError(500, "INTERNAL_ERROR", "Progress row is missing a timestamp")
    return VideoProgressData(
        videoId=video_id,
        status=cast("Literal['NOT_STARTED', 'IN_PROGRESS', 'COMPLETED']", status),
        positionSec=float(position),
        durationSec=duration_sec,
        validWatchedSec=float(watched),
        completed=status == "COMPLETED",
        lastSequence=sequence,
        nextSequence=sequence + 1,
        progressVersion=int(str(row["version"])),
        updatedAt=updated_at.replace(tzinfo=UTC) if updated_at.tzinfo is None else updated_at,
    )


def _naive_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value
    return value.astimezone(UTC).replace(tzinfo=None)
