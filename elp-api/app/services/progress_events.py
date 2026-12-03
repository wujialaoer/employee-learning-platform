"""进度事件编排：幂等、sequence、会话校验、策略调用与同事务汇总。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Protocol

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import utc_now
from app.models.learning_session import LearningSession
from app.models.progress import ProgressEvent
from app.services.media_cleanup import write_operation_log
from app.services.progress_repository import (
    ProgressState,
    append_event,
    apply_progress,
    ensure_progress,
    event_by_id,
    lock_course_summary,
    response_snapshot,
    update_course_summary,
)
from app.services.session import AuthError


@dataclass(frozen=True)
class ProgressEventInput:
    event_id: str
    session_id: str
    sequence: int
    position_sec: Decimal
    watched_delta_sec: Decimal
    client_occurred_at: datetime


@dataclass(frozen=True)
class ProgressDecision:
    position_sec: Decimal
    valid_delta_sec: Decimal
    completed: bool


class ProgressPolicy(Protocol):
    def calculate(
        self,
        previous: ProgressState,
        event: ProgressEventInput,
        *,
        received_at: datetime,
        completion_threshold_ratio: float,
    ) -> ProgressDecision: ...


@dataclass(frozen=True)
class ProgressEventResult:
    videoId: str
    status: str
    positionSec: float
    durationSec: int
    validWatchedSec: float
    completed: bool
    lastSequence: int
    nextSequence: int
    processingResult: str
    progressVersion: int
    updatedAt: datetime


def _result(
    video_id: str,
    state: ProgressState,
    processing_result: str,
) -> ProgressEventResult:
    return ProgressEventResult(
        videoId=video_id,
        status=state.status,
        positionSec=float(state.position_sec),
        durationSec=state.duration_sec,
        validWatchedSec=float(state.valid_watched_sec),
        completed=state.status == "COMPLETED",
        lastSequence=state.last_sequence,
        nextSequence=state.last_sequence + 1,
        processingResult=processing_result,
        progressVersion=state.version,
        updatedAt=state.updated_at,
    )


def _snapshot(result: ProgressEventResult) -> dict[str, object]:
    return {
        "videoId": result.videoId,
        "status": result.status,
        "positionSec": result.positionSec,
        "durationSec": result.durationSec,
        "validWatchedSec": result.validWatchedSec,
        "completed": result.completed,
        "lastSequence": result.lastSequence,
        "nextSequence": result.nextSequence,
        "processingResult": result.processingResult,
        "progressVersion": result.progressVersion,
        "updatedAt": result.updatedAt.isoformat(),
    }


def _from_snapshot(snapshot: dict[str, object]) -> ProgressEventResult:
    return ProgressEventResult(
        videoId=str(snapshot["videoId"]),
        status=str(snapshot["status"]),
        positionSec=float(str(snapshot["positionSec"])),
        durationSec=int(str(snapshot["durationSec"])),
        validWatchedSec=float(str(snapshot["validWatchedSec"])),
        completed=bool(snapshot["completed"]),
        lastSequence=int(str(snapshot["lastSequence"])),
        nextSequence=int(str(snapshot["nextSequence"])),
        processingResult=str(snapshot["processingResult"]),
        progressVersion=int(str(snapshot["progressVersion"])),
        updatedAt=datetime.fromisoformat(str(snapshot["updatedAt"])),
    )


def _log_snapshot(
    db: Session, event_id: str, result: ProgressEventResult, user_id: str, request_id: str
) -> None:
    write_operation_log(
        db,
        operator_id=user_id,
        action=(
            "PROGRESS_EVENT_APPLIED"
            if result.processingResult == "APPLIED"
            else "PROGRESS_EVENT_STALE"
        ),
        target_type="progress_event",
        target_id=event_id,
        detail=_snapshot(result),
        # AGENTS §6 要求日志按 requestId 贯通；缺失时退回事件 ID 以保证可关联但不留空值。
        request_id=request_id or event_id,
    )


def _event_snapshot(
    db: Session,
    existing: ProgressEvent,
    *,
    user_id: str,
    course_id: str,
    video_id: str,
) -> dict[str, object]:
    if (
        existing.user_id != user_id
        or existing.course_id != course_id
        or existing.video_id != video_id
    ):
        raise AuthError(409, "INVALID_REQUEST", "Progress event scope does not match")
    snapshot = response_snapshot(db, existing.event_id)
    if snapshot is None:
        raise AuthError(
            409, "PROGRESS_EVENT_SNAPSHOT_MISSING", "Progress event snapshot is missing"
        )
    return snapshot


def apply_progress_event(
    db: Session,
    *,
    user_id: str,
    course_id: str,
    video_id: str,
    event: ProgressEventInput,
    policy: ProgressPolicy,
    completion_threshold_ratio: float,
    session_ttl_seconds: int = 1800,
    request_id: str = "",
) -> ProgressEventResult:
    existing = event_by_id(db, event.event_id)
    if existing is not None:
        snapshot = _event_snapshot(
            db,
            existing,
            user_id=user_id,
            course_id=course_id,
            video_id=video_id,
        )
        return _from_snapshot(snapshot)

    # 结束只读幂等查询建立的 REPEATABLE READ 快照，后续行锁使用当前读，避免并发等待后 1020。
    db.commit()
    now = utc_now()
    session = db.scalar(
        select(LearningSession).where(LearningSession.id == event.session_id).with_for_update()
    )
    if session is None or session.user_id != user_id or session.course_id != course_id:
        raise AuthError(404, "NOT_FOUND", "Learning session not found")
    if session.status != "ACTIVE" or session.expires_at <= now:
        raise AuthError(409, "SESSION_SUPERSEDED", "Learning session is no longer active")

    video = (
        db.execute(
            text(
                "SELECT v.duration_sec, c.status FROM videos v"
                " JOIN course_chapters ch ON ch.id = v.chapter_id"
                " JOIN courses c ON c.id = ch.course_id"
                " WHERE v.id = :video_id AND ch.course_id = :course_id"
                "   AND ch.enabled = 1 AND v.enabled = 1 AND v.status = 'READY'"
            ),
            {"video_id": video_id, "course_id": course_id},
        )
        .mappings()
        .first()
    )
    if video is None or str(video["status"]) != "PUBLISHED":
        raise AuthError(404, "NOT_FOUND", "Video not found")
    duration = int(video["duration_sec"])
    # Browser media duration can be fractional while the frozen metadata column is
    # an integer.  Accept sub-second rounding/truncation drift, then clamp the
    # applied position to the authoritative duration instead of returning a 400.
    position_tolerance = Decimal("1")
    if (
        event.position_sec < 0
        or event.position_sec > Decimal(duration) + position_tolerance
        or event.watched_delta_sec < 0
    ):
        raise AuthError(400, "INVALID_REQUEST", "Invalid progress values")

    # Serialize all videos of this user/course before locking video_progress.  The
    # summary update then uses current reads and cannot overwrite a newer cross-video
    # completion with an older transaction snapshot.
    lock_course_summary(db, user_id=user_id, course_id=course_id, now=now)
    state = ensure_progress(
        db,
        user_id=user_id,
        course_id=course_id,
        video_id=video_id,
        duration_sec=duration,
        now=now,
        # 首行 last_watched_at 以本事件接收时间播种：会话静置时间不得折算为有效观看
        # （AGENTS §4.4 只计连续正向播放），首个事件 valid_delta=0。
        watched_since=now,
    )
    next_sequence = state.last_sequence + 1
    if event.sequence > next_sequence:
        raise AuthError(
            409,
            "SEQUENCE_CONFLICT",
            "Progress sequence is ahead of the server",
            data={"nextSequence": next_sequence},
        )

    if event.sequence < next_sequence:
        session.last_activity_at = now
        # STALE 事件不改变服务端进度事实，因此不续期会话；否则客户端可用旧序号无限保活。
        append_event(
            db,
            event_id=event.event_id,
            session_id=event.session_id,
            user_id=user_id,
            course_id=course_id,
            video_id=video_id,
            sequence=event.sequence,
            position_sec=event.position_sec,
            watched_delta_sec=event.watched_delta_sec,
            client_occurred_at=event.client_occurred_at,
            received_at=now,
            processing_result="STALE",
        )
        result = _result(video_id, state, "STALE")
        _log_snapshot(db, event.event_id, result, user_id, request_id)
        # 并发重放同一 eventId 时 STALE 分支同样会撞 uk_progress_events_event；
        # 与 APPLIED 分支一致地回滚后按首次快照返回，契约要求"重复事件返回首次结果"。
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            existing = event_by_id(db, event.event_id)
            if existing is None:
                raise
            snapshot = _event_snapshot(
                db,
                existing,
                user_id=user_id,
                course_id=course_id,
                video_id=video_id,
            )
            return _from_snapshot(snapshot)
        return result

    decision = policy.calculate(
        state,
        event,
        received_at=now,
        completion_threshold_ratio=completion_threshold_ratio,
    )
    session.last_activity_at = now
    # TTL 被调小时不得让 ACTIVE 会话过期时间回退，否则触发器 SIGNAL 导致 500。
    session.expires_at = max(
        session.expires_at, now + timedelta(seconds=session_ttl_seconds)
    )
    position = min(max(decision.position_sec, Decimal(0)), Decimal(duration))
    valid_delta = max(decision.valid_delta_sec, Decimal(0))
    applied = apply_progress(
        db,
        state,
        position_sec=position,
        valid_watched_sec=state.valid_watched_sec + valid_delta,
        completed=decision.completed,
        sequence=event.sequence,
        received_at=now,
    )
    update_course_summary(
        db,
        user_id=user_id,
        course_id=course_id,
        received_at=now,
    )
    append_event(
        db,
        event_id=event.event_id,
        session_id=event.session_id,
        user_id=user_id,
        course_id=course_id,
        video_id=video_id,
        sequence=event.sequence,
        position_sec=event.position_sec,
        watched_delta_sec=event.watched_delta_sec,
        client_occurred_at=event.client_occurred_at,
        received_at=now,
        processing_result="APPLIED",
    )
    result = _result(video_id, applied, "APPLIED")
    _log_snapshot(db, event.event_id, result, user_id, request_id)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = event_by_id(db, event.event_id)
        if existing is None:
            raise
        snapshot = _event_snapshot(
            db,
            existing,
            user_id=user_id,
            course_id=course_id,
            video_id=video_id,
        )
        return _from_snapshot(snapshot)
    return result
