"""空草稿课程物理删除服务（含业务依赖校验与不可变操作留痕）。"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.schemas.course import CourseDeleteData
from app.services.course_access import CourseAccess, load_visible_course
from app.services.course_mutations import CourseMutationBase
from app.services.session import AuthError, CurrentSession


class CourseDeletionBase(CourseMutationBase):
    """仅允许物理删除无任何业务依赖的 ``DRAFT`` 空草稿课程。"""

    def delete_draft(
        self,
        current: CurrentSession,
        access: CourseAccess,
        course_id: str,
        request_id: str,
    ) -> CourseDeleteData:
        """仅删除无任何业务依赖的 DRAFT 课程，并保留不可变操作日志。"""
        course = load_visible_course(self.db, course_id, access, for_update=True)
        if course.status != "DRAFT":
            raise AuthError(
                409,
                "INVALID_STATE_TRANSITION",
                "Only draft courses can be deleted",
            )
        dependencies = self.db.execute(
            text(
                "SELECT"
                " (SELECT COUNT(*) FROM course_chapters WHERE course_id = :course_id) AS chapters,"
                " (SELECT COUNT(*) FROM videos v JOIN course_chapters ch ON ch.id = v.chapter_id"
                "   WHERE ch.course_id = :course_id) AS videos,"
                " (SELECT COUNT(*) FROM media_jobs WHERE course_id = :course_id) AS media_jobs,"
                " (SELECT COUNT(*) FROM course_audit_records"
                "   WHERE course_id = :course_id) AS audits,"
                " (SELECT COUNT(*) FROM learning_sessions"
                "   WHERE course_id = :course_id) AS sessions,"
                " (SELECT COUNT(*) FROM course_learning_records"
                "   WHERE course_id = :course_id) AS learning,"
                " (SELECT COUNT(*) FROM video_progress WHERE course_id = :course_id) AS progress,"
                " (SELECT COUNT(*) FROM course_ratings WHERE course_id = :course_id) AS ratings,"
                " (SELECT COUNT(*) FROM course_comments WHERE course_id = :course_id) AS comments"
            ),
            {"course_id": course_id},
        ).mappings().one()
        if any(int(value) for value in dependencies.values()):
            raise AuthError(
                409,
                "COURSE_NOT_EMPTY",
                "Draft course has business dependencies and cannot be deleted",
            )
        self._write_operation_log(
            operator_id=current.user.id,
            action="COURSE_DELETE",
            target_id=course_id,
            detail={"title": course.title},
            request_id=request_id,
        )
        try:
            self.db.delete(course)
            self.db.commit()
        except DBAPIError as exc:
            self.db.rollback()
            original = getattr(exc, "orig", None)
            arguments = getattr(original, "args", ())
            if arguments and arguments[0] in {1451, 1452}:
                raise AuthError(
                    409,
                    "COURSE_NOT_EMPTY",
                    "Draft course has business dependencies and cannot be deleted",
                ) from exc
            raise
        return CourseDeleteData(courseId=course_id, deleted=True)
