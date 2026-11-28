"""学员流与预览流的资源可见性校验。"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.chapter import CourseChapter
from app.models.course import Course
from app.models.video import Video
from app.services.course_access import load_visible_course, resolve_access
from app.services.course_catalog import require_learn_permission
from app.services.session import AuthError, CurrentSession


def _ready_video(db: Session, course_id: str, video_id: str) -> Video:
    video = db.scalar(
        select(Video)
        .join(CourseChapter, CourseChapter.id == Video.chapter_id)
        .where(
            Video.id == video_id,
            CourseChapter.course_id == course_id,
            CourseChapter.enabled.is_(True),
            Video.enabled.is_(True),
            Video.status == "READY",
        )
    )
    if video is None:
        raise AuthError(404, "NOT_FOUND", "Video not found")
    return video


def learning_video(db: Session, current: CurrentSession, course_id: str, video_id: str) -> Video:
    require_learn_permission(current)
    course = db.scalar(select(Course).where(Course.id == course_id, Course.status == "PUBLISHED"))
    if course is None:
        raise AuthError(404, "COURSE_NOT_FOUND", "Course not found")
    return _ready_video(db, course_id, video_id)


def preview_video(db: Session, current: CurrentSession, course_id: str, video_id: str) -> Video:
    access = resolve_access(current)
    load_visible_course(db, course_id, access)
    return _ready_video(db, course_id, video_id)
