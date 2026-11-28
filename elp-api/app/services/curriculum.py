"""章节与视频管理服务：授权、状态锁、乐观锁、清理和派生任务调度。"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.models.chapter import CourseChapter
from app.models.course import Course
from app.models.video import Video
from app.schemas.curriculum import (
    ChapterData,
    ChapterMutationData,
    CreateChapterRequest,
    CurriculumDeleteData,
    UpdateChapterRequest,
    UpdateVideoRequest,
    VideoData,
    VideoMutationData,
)
from app.services.course_access import (
    CourseAccess,
    CourseFacts,
    assert_editable,
    load_visible_course,
    resolve_access,
    translate_db_error,
    validation_error,
)
from app.services.media_cleanup import (
    cleanup_chapter,
    cleanup_video,
    schedule_refresh_jobs,
    write_operation_log,
)
from app.services.session import AuthError, CurrentSession


def _chapter_data(chapter: CourseChapter) -> ChapterData:
    return ChapterData(
        id=chapter.id,
        title=chapter.title,
        sortOrder=chapter.sort_order,
        enabled=chapter.enabled,
        version=int(chapter.version),
    )


def _video_data(video: Video) -> VideoData:
    return VideoData(
        id=video.id,
        chapterId=video.chapter_id,
        title=video.title,
        fileName=video.file_name,
        sizeBytes=int(video.size_bytes),
        durationSec=video.duration_sec,
        width=video.width,
        height=video.height,
        status=video.status,
        enabled=video.enabled,
        sortOrder=video.sort_order,
        version=int(video.version),
        failureReason=video.failure_reason,
    )


def _mapped_or_original(exc: DBAPIError) -> Exception:
    mapped = translate_db_error(exc)
    if mapped is not None:
        return mapped
    original = getattr(exc, "orig", exc)
    args = tuple(getattr(original, "args", ()) or ())
    if args and args[0] == 1062:
        return validation_error("sortOrder", "Sort order already exists")
    return exc


def _version_conflict(resource_version: int, course_version: int) -> AuthError:
    return AuthError(
        409,
        "VERSION_CONFLICT",
        "Resource has been modified",
        data={"version": resource_version, "courseVersion": course_version},
    )


def _not_found(resource: str) -> AuthError:
    return AuthError(404, "NOT_FOUND", f"{resource} not found")


class CurriculumService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def _editable_course(
        self, current: CurrentSession, course_id: str
    ) -> tuple[Course, CourseAccess]:
        access = resolve_access(current)
        course = load_visible_course(self.db, course_id, access, for_update=True)
        assert_editable(access, CourseFacts.from_course(course))
        return course, access

    def _chapter(
        self, course_id: str, chapter_id: str, *, for_update: bool = False
    ) -> CourseChapter:
        stmt = select(CourseChapter).where(
            CourseChapter.id == chapter_id, CourseChapter.course_id == course_id
        )
        if for_update:
            stmt = stmt.with_for_update()
        chapter = self.db.scalar(stmt)
        if chapter is None:
            raise _not_found("Chapter")
        return chapter

    def _video(self, course_id: str, video_id: str, *, for_update: bool = False) -> Video:
        stmt = (
            select(Video)
            .join(CourseChapter, CourseChapter.id == Video.chapter_id)
            .where(Video.id == video_id, CourseChapter.course_id == course_id)
        )
        if for_update:
            stmt = stmt.with_for_update()
        video = self.db.scalar(stmt)
        if video is None:
            raise _not_found("Video")
        return video

    def _ensure_chapter_sort_free(
        self, course_id: str, sort_order: int, *, excluding: str | None = None
    ) -> None:
        stmt = select(CourseChapter.id).where(
            CourseChapter.course_id == course_id, CourseChapter.sort_order == sort_order
        )
        if excluding is not None:
            stmt = stmt.where(CourseChapter.id != excluding)
        if self.db.scalar(stmt) is not None:
            raise validation_error("sortOrder", "Sort order already exists")

    def _ensure_video_sort_free(
        self, chapter_id: str, sort_order: int, *, excluding: str | None = None
    ) -> None:
        stmt = select(Video.id).where(
            Video.chapter_id == chapter_id, Video.sort_order == sort_order
        )
        if excluding is not None:
            stmt = stmt.where(Video.id != excluding)
        if self.db.scalar(stmt) is not None:
            raise validation_error("sortOrder", "Sort order already exists")

    def create_chapter(
        self,
        current: CurrentSession,
        course_id: str,
        payload: CreateChapterRequest,
        request_id: str,
    ) -> ChapterMutationData:
        course, _ = self._editable_course(current, course_id)
        self._ensure_chapter_sort_free(course_id, payload.sortOrder)
        chapter = CourseChapter(
            course_id=course_id,
            title=payload.title,
            sort_order=payload.sortOrder,
            enabled=payload.enabled,
            version=0,
        )
        try:
            self.db.add(chapter)
            self.db.flush()
            self.db.refresh(course)
            write_operation_log(
                self.db,
                operator_id=current.user.id,
                action="CHAPTER_CREATE",
                target_type="chapter",
                target_id=chapter.id,
                detail={"courseId": course_id, "sortOrder": chapter.sort_order},
                request_id=request_id,
            )
            self.db.commit()
        except DBAPIError as exc:
            self.db.rollback()
            raise _mapped_or_original(exc) from exc
        return ChapterMutationData(
            chapter=_chapter_data(chapter), courseVersion=int(course.version)
        )

    def update_chapter(
        self,
        current: CurrentSession,
        course_id: str,
        chapter_id: str,
        payload: UpdateChapterRequest,
        request_id: str,
    ) -> ChapterMutationData:
        course, _ = self._editable_course(current, course_id)
        chapter = self._chapter(course_id, chapter_id, for_update=True)
        if payload.version != int(chapter.version):
            raise _version_conflict(int(chapter.version), int(course.version))

        next_title = chapter.title if payload.title is None else payload.title
        next_sort = chapter.sort_order if payload.sortOrder is None else payload.sortOrder
        next_enabled = chapter.enabled if payload.enabled is None else payload.enabled
        changed = (
            next_title != chapter.title
            or next_sort != chapter.sort_order
            or next_enabled != chapter.enabled
        )
        if not changed:
            self.db.refresh(course)
            self.db.commit()
            return ChapterMutationData(
            chapter=_chapter_data(chapter), courseVersion=int(course.version)
        )

        sort_changed = next_sort != chapter.sort_order
        enabled_changed = next_enabled != chapter.enabled
        self._ensure_chapter_sort_free(course_id, next_sort, excluding=chapter.id)
        chapter.title = next_title
        chapter.sort_order = next_sort
        chapter.enabled = next_enabled
        chapter.version = int(chapter.version) + 1
        try:
            self.db.flush()
            self.db.refresh(course)
            if sort_changed or enabled_changed:
                schedule_refresh_jobs(self.db, course_id)
            write_operation_log(
                self.db,
                operator_id=current.user.id,
                action="CHAPTER_UPDATE",
                target_type="chapter",
                target_id=chapter.id,
                detail={
                    "courseId": course_id,
                    "version": int(chapter.version),
                    "sortOrder": next_sort,
                    "enabled": next_enabled,
                },
                request_id=request_id,
            )
            self.db.commit()
        except DBAPIError as exc:
            self.db.rollback()
            raise _mapped_or_original(exc) from exc
        return ChapterMutationData(
            chapter=_chapter_data(chapter), courseVersion=int(course.version)
        )

    def delete_chapter(
        self, current: CurrentSession, course_id: str, chapter_id: str, request_id: str
    ) -> CurriculumDeleteData:
        course, _ = self._editable_course(current, course_id)
        self._chapter(course_id, chapter_id, for_update=True)
        try:
            cleanup_chapter(
                self.db,
                course_id=course_id,
                chapter_id=chapter_id,
                operator_id=current.user.id,
                request_id=request_id,
            )
            self.db.flush()
            self.db.refresh(course)
            schedule_refresh_jobs(self.db, course_id)
            self.db.commit()
        except DBAPIError as exc:
            self.db.rollback()
            raise _mapped_or_original(exc) from exc
        return CurriculumDeleteData(courseVersion=int(course.version))

    def get_video(self, current: CurrentSession, course_id: str, video_id: str) -> VideoData:
        access = resolve_access(current)
        load_visible_course(self.db, course_id, access)
        return _video_data(self._video(course_id, video_id))

    def update_video(
        self,
        current: CurrentSession,
        course_id: str,
        video_id: str,
        payload: UpdateVideoRequest,
        request_id: str,
    ) -> VideoMutationData:
        course, _ = self._editable_course(current, course_id)
        video = self._video(course_id, video_id, for_update=True)
        if payload.version != int(video.version):
            raise _version_conflict(int(video.version), int(course.version))

        next_title = video.title if payload.title is None else payload.title
        next_sort = video.sort_order if payload.sortOrder is None else payload.sortOrder
        next_enabled = video.enabled if payload.enabled is None else payload.enabled
        changed = (
            next_title != video.title
            or next_sort != video.sort_order
            or next_enabled != video.enabled
        )
        if not changed:
            self.db.refresh(course)
            self.db.commit()
            return VideoMutationData(video=_video_data(video), courseVersion=int(course.version))

        sort_changed = next_sort != video.sort_order
        enabled_changed = next_enabled != video.enabled
        self._ensure_video_sort_free(video.chapter_id, next_sort, excluding=video.id)
        video.title = next_title
        video.sort_order = next_sort
        video.enabled = next_enabled
        video.version = int(video.version) + 1
        try:
            self.db.flush()
            self.db.refresh(course)
            if sort_changed or enabled_changed:
                schedule_refresh_jobs(self.db, course_id)
            write_operation_log(
                self.db,
                operator_id=current.user.id,
                action="VIDEO_UPDATE",
                target_type="video",
                target_id=video.id,
                detail={
                    "courseId": course_id,
                    "version": int(video.version),
                    "sortOrder": next_sort,
                    "enabled": next_enabled,
                },
                request_id=request_id,
            )
            self.db.commit()
        except DBAPIError as exc:
            self.db.rollback()
            raise _mapped_or_original(exc) from exc
        return VideoMutationData(video=_video_data(video), courseVersion=int(course.version))

    def delete_video(
        self, current: CurrentSession, course_id: str, video_id: str, request_id: str
    ) -> CurriculumDeleteData:
        course, _ = self._editable_course(current, course_id)
        video = self._video(course_id, video_id, for_update=True)
        try:
            cleanup_video(
                self.db,
                course_id=course_id,
                video_id=video.id,
                object_key=video.object_key,
                operator_id=current.user.id,
                request_id=request_id,
            )
            self.db.flush()
            self.db.refresh(course)
            schedule_refresh_jobs(self.db, course_id)
            self.db.commit()
        except DBAPIError as exc:
            self.db.rollback()
            raise _mapped_or_original(exc) from exc
        return CurriculumDeleteData(courseVersion=int(course.version))
