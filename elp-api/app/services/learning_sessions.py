"""学习会话创建、同键复用、滑动 TTL 与新键替代。"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, timedelta

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import utc_now
from app.models.course import Course
from app.models.learning_session import LearningSession
from app.schemas.learning_session import (
    CreateLearningSessionRequest,
    CurrentVideoData,
    LearningSessionData,
    PlaybackData,
    SessionLearningData,
)
from app.services.course_catalog import require_learn_permission
from app.services.session import AuthError, CurrentSession


def _published_course(db: Session, current: CurrentSession, course_id: str) -> None:
    require_learn_permission(current)
    course = db.scalar(select(Course).where(Course.id == course_id, Course.status == "PUBLISHED"))
    if course is None:
        raise AuthError(404, "COURSE_NOT_FOUND", "Course not found")


def _valid_video(db: Session, course_id: str, video_id: str) -> bool:
    return (
        db.execute(
            text(
                "SELECT 1 FROM videos v JOIN course_chapters ch ON ch.id = v.chapter_id"
                " WHERE v.id = :video_id AND ch.course_id = :course_id"
                "   AND ch.enabled = 1 AND v.enabled = 1 AND v.status = 'READY'"
            ),
            {"video_id": video_id, "course_id": course_id},
        ).scalar_one_or_none()
        is not None
    )


def _select_video(
    db: Session, current: CurrentSession, course_id: str
) -> Mapping[str, object] | None:
    row = db.execute(
        text(
            "SELECT v.id, v.chapter_id, v.title, v.duration_sec, vp.status, vp.position_sec,"
            " vp.last_sequence, vp.last_watched_at FROM videos v"
            " JOIN course_chapters ch ON ch.id = v.chapter_id"
            " LEFT JOIN video_progress vp ON vp.user_id = :user_id"
            "  AND vp.course_id = :course_id AND vp.video_id = v.id"
            " WHERE ch.course_id = :course_id AND ch.enabled = 1 AND v.enabled = 1"
            "   AND v.status = 'READY'"
            " ORDER BY (vp.status = 'COMPLETED') ASC, vp.last_watched_at IS NULL,"
            "  vp.last_watched_at DESC, ch.sort_order, v.sort_order, v.id LIMIT 1"
        ),
        {"user_id": current.user.id, "course_id": course_id},
    ).mappings().first()
    return None if row is None else dict(row)


def _video_row(
    db: Session, current: CurrentSession, course_id: str, video_id: str
) -> dict[str, object]:
    row = db.execute(
        text(
            "SELECT v.id, v.chapter_id, v.title, v.duration_sec, vp.status, vp.position_sec,"
            " vp.last_sequence FROM videos v"
            " JOIN course_chapters ch ON ch.id = v.chapter_id"
            " LEFT JOIN video_progress vp ON vp.user_id = :user_id"
            "  AND vp.course_id = :course_id AND vp.video_id = v.id"
            " WHERE v.id = :video_id AND ch.course_id = :course_id"
        ),
        {"user_id": current.user.id, "course_id": course_id, "video_id": video_id},
    ).mappings().one()
    return dict(row)


def _learning_summary(
    db: Session, current: CurrentSession, course_id: str
) -> SessionLearningData:
    row = db.execute(
        text(
            "SELECT"
            " (SELECT COUNT(*) FROM course_chapters ch JOIN videos v ON v.chapter_id = ch.id"
            "   WHERE ch.course_id = :course_id AND ch.enabled = 1 AND v.enabled = 1"
            "     AND v.status = 'READY') AS total_count,"
            " (SELECT COUNT(*) FROM video_progress vp"
            "   WHERE vp.user_id = :user_id AND vp.course_id = :course_id"
            "     AND vp.status = 'COMPLETED') AS completed_count,"
            " (SELECT status FROM course_learning_records"
            "   WHERE user_id = :user_id AND course_id = :course_id) AS course_status"
        ),
        {"user_id": current.user.id, "course_id": course_id},
    ).mappings().one()
    total = int(row["total_count"])
    completed = int(row["completed_count"])
    status = str(row["course_status"] or "NOT_STARTED")
    return SessionLearningData(
        status=status,
        completedVideoCount=completed,
        totalVideoCount=total,
    )


def _response(
    db: Session,
    current: CurrentSession,
    session: LearningSession,
    video: Mapping[str, object],
) -> LearningSessionData:
    completed = video["status"] == "COMPLETED"
    position = int(float(str(video["position_sec"] or 0)))
    return LearningSessionData(
        sessionId=session.id,
        sessionKey=session.session_key,
        nextSequence=int(str(video["last_sequence"] or 0)) + 1,
        expiresAt=session.expires_at.replace(tzinfo=UTC),
        currentVideo=CurrentVideoData(
            id=str(video["id"]),
            chapterId=str(video["chapter_id"]),
            title=str(video["title"]),
            durationSec=int(str(video["duration_sec"])),
        ),
        learning=_learning_summary(db, current, session.course_id),
        playback=PlaybackData(
            completed=completed,
            startMode="FROM_START" if completed else "RESUME",
            recommendedStartSec=0 if completed else position,
            resumePositionSec=position,
        ),
    )


def create_or_resume_session(
    db: Session,
    current: CurrentSession,
    course_id: str,
    payload: CreateLearningSessionRequest,
    settings: Settings,
) -> LearningSessionData:
    _published_course(db, current, course_id)
    now = utc_now()
    ttl = timedelta(seconds=settings.learning_session_ttl_seconds)
    session_key = str(payload.sessionKey)
    requested_video = None if payload.videoId is None else str(payload.videoId)
    if requested_video is not None and not _valid_video(db, course_id, requested_video):
        raise AuthError(404, "NOT_FOUND", "Video not found")

    existing = db.scalar(
        select(LearningSession)
        .where(
            LearningSession.user_id == current.user.id,
            LearningSession.course_id == course_id,
            LearningSession.session_key == session_key,
        )
        .order_by(LearningSession.started_at.desc())
        .with_for_update()
    )
    if existing is not None and existing.status == "ACTIVE" and existing.expires_at > now:
        video_id = requested_video or existing.current_video_id
        if video_id is None or not _valid_video(db, course_id, video_id):
            selected = _select_video(db, current, course_id)
            if selected is None:
                raise AuthError(404, "NOT_FOUND", "Course has no valid video")
            video_id = str(selected["id"])
        existing.current_video_id = video_id
        existing.last_activity_at = now
        # 续期不得缩短已登记的过期时间，否则 TTL 调小会触发起续期约束的触发器 SIGNAL。
        existing.expires_at = max(existing.expires_at, now + ttl)
        db.commit()
        video = _video_row(db, current, course_id, video_id)
        return _response(db, current, existing, video)

    active = db.scalars(
        select(LearningSession)
        .where(
            LearningSession.user_id == current.user.id,
            LearningSession.course_id == course_id,
            LearningSession.status == "ACTIVE",
        )
        .with_for_update()
    ).all()
    for old in active:
        old.status = "EXPIRED"
    if existing is not None and existing.status == "ACTIVE":
        existing.status = "EXPIRED"
    selected = (
        _video_row(db, current, course_id, requested_video)
        if requested_video is not None
        else _select_video(db, current, course_id)
    )
    if selected is None:
        raise AuthError(404, "NOT_FOUND", "Course has no valid video")
    session = LearningSession(
        user_id=current.user.id,
        course_id=course_id,
        session_key=session_key,
        current_video_id=str(selected["id"]),
        status="ACTIVE",
        started_at=now,
        last_activity_at=now,
        expires_at=now + ttl,
    )
    try:
        db.add(session)
        db.flush()
        db.execute(
            text(
                "UPDATE learning_sessions SET status = 'SUPERSEDED', superseded_by = :session_id"
                " WHERE user_id = :user_id AND course_id = :course_id"
                "   AND status = 'EXPIRED' AND superseded_by IS NULL"
            ),
            {
                "session_id": session.id,
                "user_id": current.user.id,
                "course_id": course_id,
            },
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AuthError(
            409, "SESSION_ACTIVE_CONFLICT", "Another learning session is active"
        ) from exc
    return _response(db, current, session, selected)
