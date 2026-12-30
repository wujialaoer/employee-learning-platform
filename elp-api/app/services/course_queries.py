"""课程管理只读查询服务（教学工作台、我的课程/全部课程、编辑详情与课程预览）。"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, cast

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.schemas.course import (
    AuditAction,
    CourseAuditRecordItem,
    CourseChapterItem,
    CourseDetailData,
    CourseLecturerRef,
    CourseListData,
    CourseListQuery,
    CoursePreviewData,
    CourseStatus,
    CourseVideoItem,
    DashboardSummaryData,
    LecturerDashboardData,
    ManagementCourseItem,
    VideoStatus,
    naive_utc,
)
from app.services.course_access import (
    CourseAccess,
    capabilities,
    course_not_found,
    cover_reference,
    load_visible_course,
)
from app.services.course_helpers import (
    AUDIT_RECORD_LIMIT,
    COURSE_ORDER_SQL,
    COURSE_SELECT_SQL,
    RECENT_COURSE_LIMIT,
    as_aware,
    as_aware_required,
    as_bool,
    as_int,
    as_optional_int,
    as_status,
    as_text,
    category_ref,
    count_sql,
    course_facts,
    escape_like,
    filtered_sql,
)


class CourseQueryBase:
    """课程管理只读查询基类。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    def dashboard(self, access: CourseAccess) -> LecturerDashboardData:
        """教学工作台：只统计当前讲师本人课程。"""
        summary = self._row(
            """
SELECT COUNT(*) AS course_count,
       COALESCE(SUM(CASE WHEN status = 'DRAFT' THEN 1 ELSE 0 END), 0) AS draft_count,
       COALESCE(SUM(CASE WHEN status = 'PENDING_REVIEW' THEN 1 ELSE 0 END), 0) AS pending_count,
       COALESCE(SUM(CASE WHEN status = 'PUBLISHED' THEN 1 ELSE 0 END), 0) AS published_count,
       COALESCE(SUM(CASE WHEN status = 'REJECTED' THEN 1 ELSE 0 END), 0) AS rejected_count,
       COALESCE(SUM(CASE WHEN status = 'OFFLINE' THEN 1 ELSE 0 END), 0) AS offline_count
  FROM courses
 WHERE lecturer_id = :scope_lecturer_id
""",
            {"scope_lecturer_id": access.user_id},
        )
        pending_reply = self._row(
            "SELECT COUNT(*) AS pending_reply_count"
            " FROM v_lecturer_pending_comment_replies WHERE lecturer_id = :scope_lecturer_id",
            {"scope_lecturer_id": access.user_id},
        )
        rows = self._rows(
            clauses=["ownCourses"],
            params={"scope_lecturer_id": access.user_id},
            limit=RECENT_COURSE_LIMIT,
        )
        return LecturerDashboardData(
            summary=DashboardSummaryData(
                courseCount=as_int(summary["course_count"]),
                draftCount=as_int(summary["draft_count"]),
                pendingReviewCount=as_int(summary["pending_count"]),
                publishedCount=as_int(summary["published_count"]),
                rejectedCount=as_int(summary["rejected_count"]),
                pendingReplyCount=as_int(pending_reply["pending_reply_count"]),
            ),
            recentCourses=[self._list_item(row, access) for row in rows],
        )

    def list_courses(self, access: CourseAccess, query: CourseListQuery) -> CourseListData:
        """我的课程与全部课程列表：讲师强制本人，管理员按筛选条件全量查询。"""
        clauses: list[str] = []
        params: dict[str, Any] = {}
        if access.is_administrator:
            if query.lecturerId is not None:
                clauses.append("lecturerId")
                params["filter_lecturer_id"] = query.lecturerId
        else:
            clauses.append("ownCourses")
            params["scope_lecturer_id"] = access.user_id
        if query.keyword:
            clauses.append("keyword")
            params["filter_keyword"] = f"%{escape_like(query.keyword)}%"
        if query.categoryId is not None:
            clauses.append("categoryId")
            params["filter_category_id"] = query.categoryId
        if query.status is not None:
            clauses.append("status")
            params["filter_status"] = query.status
        if query.submittedFrom is not None:
            clauses.append("submittedFrom")
            params["filter_submitted_from"] = naive_utc(query.submittedFrom)
        if query.submittedTo is not None:
            clauses.append("submittedTo")
            params["filter_submitted_to"] = naive_utc(query.submittedTo)

        total = as_int(self._row(count_sql(clauses), params)["total_count"])
        page_size = query.pageSize
        rows = self._rows(
            clauses=clauses,
            params=params,
            limit=page_size,
            offset=(query.page - 1) * page_size,
        )
        return CourseListData(
            items=[self._list_item(row, access) for row in rows],
            total=total,
            page=query.page,
            pageSize=page_size,
            totalPages=(total + page_size - 1) // page_size if total else 0,
        )

    def detail(self, access: CourseAccess, course_id: str) -> CourseDetailData:
        """课程编辑详情：只读，不写任何表。"""
        load_visible_course(self.db, course_id, access)
        return self._detail(course_id, access)

    def preview(self, access: CourseAccess, course_id: str) -> CoursePreviewData:
        """课程预览：不创建学习会话，不计入学习进度或统计。"""
        load_visible_course(self.db, course_id, access)
        row = self._course_row(course_id)
        facts = course_facts(row)
        return CoursePreviewData(
            id=facts.id,
            title=str(row["title"]),
            summary=str(row["summary"]),
            categoryId=str(row["category_id"]),
            category=category_ref(row),
            status=facts.status,
            version=facts.version,
            lecturer=CourseLecturerRef(
                id=facts.lecturer_id,
                displayName=str(row["lecturer_display_name"]),
            ),
            cover=cover_reference(facts),
            chapters=self._chapters(course_id, enabled_only=True),
            videos=self._videos(course_id, enabled_only=True),
            auditRecords=self._audit_records(course_id),
            rejectionReason=as_text(row["rejection_reason"]),
            capabilities=capabilities(access, facts),
            validVideoCount=as_int(row["valid_video_count"]),
            completedVideoRecordCount=as_int(row["completed_video_record_count"]),
            visibleToLearner=facts.status == "PUBLISHED",
            submittedAt=as_aware(row["submitted_at"]),
            reviewedAt=as_aware(row["reviewed_at"]),
            publishedAt=as_aware(row["published_at"]),
        )

    def _rows(
        self,
        *,
        clauses: list[str],
        params: dict[str, Any],
        limit: int | None = None,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        statement = filtered_sql(COURSE_SELECT_SQL, clauses, COURSE_ORDER_SQL)
        bind = dict(params)
        if limit is not None:
            statement = f"{statement} LIMIT :row_limit"
            bind["row_limit"] = int(limit)
        if offset > 0:
            statement = f"{statement} OFFSET :row_offset"
            bind["row_offset"] = int(offset)
        return [dict(row) for row in self.db.execute(text(statement), bind).mappings()]

    def _course_row(self, course_id: str) -> dict[str, Any]:
        rows = self._rows(clauses=["courseId"], params={"filter_course_id": course_id})
        if not rows:
            raise course_not_found()
        return rows[0]

    def _row(self, statement: str, params: dict[str, Any]) -> dict[str, Any]:
        row = self.db.execute(text(statement), params).mappings().first()
        return dict(row) if row is not None else {}

    def _detail(self, course_id: str, access: CourseAccess) -> CourseDetailData:
        row = self._course_row(course_id)
        facts = course_facts(row)
        return CourseDetailData(
            id=facts.id,
            title=str(row["title"]),
            categoryId=str(row["category_id"]),
            category=category_ref(row),
            summary=str(row["summary"]),
            lecturer=CourseLecturerRef(
                id=facts.lecturer_id,
                displayName=str(row["lecturer_display_name"]),
            ),
            status=facts.status,
            version=facts.version,
            rejectionReason=as_text(row["rejection_reason"]),
            cover=cover_reference(facts),
            chapters=self._chapters(course_id, enabled_only=False),
            videos=self._videos(course_id, enabled_only=False),
            capabilities=capabilities(access, facts),
            submittedAt=as_aware(row["submitted_at"]),
            reviewedAt=as_aware(row["reviewed_at"]),
            createdAt=as_aware_required(row["created_at"]),
            updatedAt=as_aware_required(row["updated_at"]),
        )

    def _list_item(self, row: Mapping[str, Any], access: CourseAccess) -> ManagementCourseItem:
        facts = course_facts(row)
        return ManagementCourseItem(
            courseId=facts.id,
            courseTitle=str(row["title"]),
            status=facts.status,
            category=category_ref(row),
            lecturer=CourseLecturerRef(
                id=facts.lecturer_id,
                displayName=str(row["lecturer_display_name"]),
            ),
            cover=cover_reference(facts),
            validVideoCount=as_int(row["valid_video_count"]),
            completedVideoRecordCount=as_int(row["completed_video_record_count"]),
            learnerCount=as_int(row["learner_count"]),
            submittedAt=as_aware(row["submitted_at"]),
            reviewedAt=as_aware(row["reviewed_at"]),
            rejectionReason=as_text(row["rejection_reason"]),
            version=facts.version,
            updatedAt=as_aware_required(row["updated_at"]),
            capabilities=capabilities(access, facts),
        )

    def _chapters(self, course_id: str, *, enabled_only: bool) -> list[CourseChapterItem]:
        statement = (
            "SELECT id, title, sort_order, enabled, version FROM course_chapters"
            " WHERE course_id = :course_id"
        )
        if enabled_only:
            statement += " AND enabled = 1"
        statement += " ORDER BY sort_order, id"
        rows = self.db.execute(text(statement), {"course_id": course_id}).mappings()
        return [
            CourseChapterItem(
                id=str(row["id"]),
                title=str(row["title"]),
                sortOrder=as_int(row["sort_order"]),
                enabled=as_bool(row["enabled"]),
                version=as_int(row["version"]),
            )
            for row in rows
        ]

    def _videos(self, course_id: str, *, enabled_only: bool) -> list[CourseVideoItem]:
        statement = (
            "SELECT v.id, v.chapter_id, v.title, v.file_name, v.size_bytes, v.duration_sec,"
            " v.width, v.height, v.status, v.enabled, v.sort_order, v.version, v.failure_reason"
            " FROM videos v JOIN course_chapters ch ON ch.id = v.chapter_id"
            " WHERE ch.course_id = :course_id"
        )
        if enabled_only:
            statement += " AND ch.enabled = 1 AND v.enabled = 1"
        statement += " ORDER BY ch.sort_order, v.sort_order, v.id"
        rows = self.db.execute(text(statement), {"course_id": course_id}).mappings()
        return [
            CourseVideoItem(
                id=str(row["id"]),
                chapterId=str(row["chapter_id"]),
                title=str(row["title"]),
                fileName=str(row["file_name"]),
                sizeBytes=as_int(row["size_bytes"]),
                durationSec=as_optional_int(row["duration_sec"]),
                width=as_optional_int(row["width"]),
                height=as_optional_int(row["height"]),
                status=cast(VideoStatus, str(row["status"])),
                enabled=as_bool(row["enabled"]),
                sortOrder=as_int(row["sort_order"]),
                version=as_int(row["version"]),
                failureReason=as_text(row["failure_reason"]),
            )
            for row in rows
        ]

    def _audit_records(self, course_id: str) -> list[CourseAuditRecordItem]:
        rows = (
            self.db.execute(
                text(
                    "SELECT ar.id, ar.action, ar.operator_id, ar.from_status, ar.to_status,"
                    " ar.reason, ar.course_version, ar.created_at,"
                    " operator.display_name AS operator_display_name"
                    " FROM course_audit_records ar"
                    " JOIN users operator ON operator.id = ar.operator_id"
                    " WHERE ar.course_id = :course_id"
                    " ORDER BY ar.created_at DESC, ar.id DESC"
                    " LIMIT :record_limit"
                ),
                {"course_id": course_id, "record_limit": AUDIT_RECORD_LIMIT},
            )
            .mappings()
            .all()
        )
        return [
            CourseAuditRecordItem(
                id=str(row["id"]),
                action=cast(AuditAction, str(row["action"])),
                operator=CourseLecturerRef(
                    id=str(row["operator_id"]),
                    displayName=str(row["operator_display_name"]),
                ),
                fromStatus=as_status(row["from_status"]),
                toStatus=cast(CourseStatus, str(row["to_status"])),
                reason=as_text(row["reason"]),
                courseVersion=as_int(row["course_version"]),
                createdAt=as_aware_required(row["created_at"]),
            )
            for row in rows
        ]
