"""P0-04B 课程管理服务（API 设计 §3.1、§3.2、§5.3、§5.6、§5.7、§9.2～§9.4、§9.6、§16）。

职责边界：

- 授权、状态权限、能力标记与数据库 SIGNAL 映射复用 ``app.services.course_access``；
  路由层只做请求装配，事务与业务规则在本模块完成。
- 课程是本项目中唯一映射为 ORM 模型的表（``app.models.course``）。章节、视频、分类、
  学习辅助、媒体任务、审核记录、幂等键和操作日志分属 P0-04A、P0-06A、P0-08、P0-09B，
  本模块只用参数化 SQL 读写，不建立第二套模型，也不使用 ``FOREIGN_KEY_CHECKS`` 绕过约束。
- ``POST /management/courses`` 的幂等语义按 API §2.5 在本模块内实现（作用域
  “用户 + 接口路径 + 幂等键”、相同请求返回首次结果、不同请求 ``409 IDEMPOTENCY_CONFLICT``、
  缺失 ``400 INVALID_REQUEST``、记录至少保留 24 小时）。共享幂等服务
  ``services/idempotency.py`` 归 P0-06B，抽取时不得改变这里的契约。
- 提交审核、审核决策与上下架归 P0-09B；本模块只在管理员编辑 ``OFFLINE`` 课程时写入
  ``action=EDIT`` 的不可变审核记录，其余写路径只追加操作日志。
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.engine import CursorResult
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.security import utc_now
from app.models.course import (
    SUMMARY_MAX_LENGTH,
    SUMMARY_MIN_LENGTH,
    TITLE_MAX_LENGTH,
    TITLE_MIN_LENGTH,
    Course,
)
from app.schemas.course import (
    AuditAction,
    CourseAuditRecordItem,
    CourseCategoryRef,
    CourseChapterItem,
    CourseDeleteData,
    CourseDetailData,
    CourseLearningAssistData,
    CourseLecturerRef,
    CourseListData,
    CourseListQuery,
    CoursePreviewData,
    CourseStatus,
    CourseVideoItem,
    CreateCourseRequest,
    DashboardSummaryData,
    LecturerDashboardData,
    ManagementCourseItem,
    UpdateCourseRequest,
    VideoStatus,
    naive_utc,
)
from app.services.course_access import (
    CourseAccess,
    CourseFacts,
    assert_editable,
    capabilities,
    category_reference,
    course_not_found,
    cover_reference,
    learning_assist_status,
    load_visible_course,
    translate_db_error,
    validation_error,
)
from app.services.media_cleanup import derived_object_keys, schedule_refresh_jobs
from app.services.session import AuthError, CurrentSession

IDEMPOTENCY_PATH = "/management/courses"
IDEMPOTENCY_KEY_MAX_LENGTH = 128
# API §2.5：幂等记录保留期至少 24 小时。
IDEMPOTENCY_RETENTION = timedelta(hours=24)
RECENT_COURSE_LIMIT = 5
AUDIT_RECORD_LIMIT = 50
COURSE_CREATE_DEADLOCK_ATTEMPTS = 3

# 列表与详情共用同一读取模型：课程作者字段 + 分类/讲师引用 + §9.3 聚合数量。
# 数量字段是计数，不是完成百分比（AGENTS §4.4）。
_COURSE_SELECT = """
SELECT c.id, c.lecturer_id, c.category_id, c.title, c.summary, c.status, c.sensitivity,
       c.version, c.cover_status, c.cover_object_key, c.source_video_id,
       c.submitted_at, c.reviewed_at, c.rejection_reason, c.published_at,
       c.created_at, c.updated_at,
       lecturer.display_name AS lecturer_display_name,
       category.name AS category_name,
       category.enabled AS category_enabled,
       (SELECT COUNT(*)
          FROM course_chapters ch
          JOIN videos v ON v.chapter_id = ch.id
         WHERE ch.course_id = c.id AND ch.enabled = 1
           AND v.enabled = 1 AND v.status = 'READY') AS valid_video_count,
       (SELECT COUNT(*)
          FROM video_progress vp
         WHERE vp.course_id = c.id AND vp.status = 'COMPLETED') AS completed_video_record_count,
       (SELECT COUNT(DISTINCT ls.user_id)
          FROM learning_sessions ls
         WHERE ls.course_id = c.id) AS learner_count
  FROM courses c
  JOIN users lecturer ON lecturer.id = c.lecturer_id
  JOIN course_categories category ON category.id = c.category_id
"""

# 只有这里出现的筛选条件会进入 SQL，取值一律使用绑定参数（AGENTS §5.2）。
_FILTER_CLAUSES: dict[str, str] = {
    "ownCourses": "c.lecturer_id = :scope_lecturer_id",
    "lecturerId": "c.lecturer_id = :filter_lecturer_id",
    "keyword": "c.title LIKE :filter_keyword ESCAPE '!'",
    "categoryId": "c.category_id = :filter_category_id",
    "status": "c.status = :filter_status",
    "submittedFrom": "c.submitted_at >= :filter_submitted_from",
    "submittedTo": "c.submitted_at <= :filter_submitted_to",
    "courseId": "c.id = :filter_course_id",
}

# 管理列表按 §9.2“最近提交或更新时间”倒序；``id`` 作稳定次级排序键。
_COURSE_ORDER = (
    "ORDER BY COALESCE(c.submitted_at, c.updated_at) DESC, c.updated_at DESC, c.id DESC"
)


@dataclass(frozen=True)
class CourseWriteResult:
    """``POST /management/courses`` 的结果：响应数据 + 幂等重放标记 + HTTP 状态。

    首次创建和相同幂等键的重放都返回 ``201`` 及首次响应结果；前端可通过 ``replayed``
    内部标记区分“已创建”和“重复提交”。
    """

    detail: CourseDetailData
    replayed: bool
    http_status: int


class CourseService:
    """课程管理工作台的读写服务；每个公开方法都在一个事务内完成。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    # ------------------------------------------------------------------
    # 读取
    # ------------------------------------------------------------------

    def dashboard(self, access: CourseAccess) -> LecturerDashboardData:
        """§9.2 教学工作台：只统计当前讲师本人课程，管理员平台工作台属于 P0-18A。"""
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
                courseCount=_int(summary["course_count"]),
                draftCount=_int(summary["draft_count"]),
                pendingReviewCount=_int(summary["pending_count"]),
                publishedCount=_int(summary["published_count"]),
                rejectedCount=_int(summary["rejected_count"]),
                pendingReplyCount=_int(pending_reply["pending_reply_count"]),
            ),
            recentCourses=[self._list_item(row, access) for row in rows],
        )

    def list_courses(self, access: CourseAccess, query: CourseListQuery) -> CourseListData:
        """§9.3 我的课程与全部课程。

        讲师传入的 ``lecturerId`` 一律被忽略，服务端强制当前用户；管理员可按讲师、
        关键词、分类、状态和提交时间范围筛选分页。
        """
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
            params["filter_keyword"] = f"%{_escape_like(query.keyword)}%"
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

        total = _int(self._row(_count_sql(clauses), params)["total_count"])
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
        """§9.4 课程编辑详情：只读，不写任何表。"""
        load_visible_course(self.db, course_id, access)
        return self._detail(course_id, access)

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
                " (SELECT COUNT(*) FROM course_comments WHERE course_id = :course_id) AS comments,"
                " (SELECT COUNT(*) FROM quizzes WHERE course_id = :course_id) AS quizzes"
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

    def preview(self, access: CourseAccess, course_id: str) -> CoursePreviewData:
        """§9.6 课程预览。

        只读取基本信息、封面占位结构、启用目录、处理状态、审核记录与查看能力；
        不创建学习会话、不写课程/视频进度、不计入学习次数或个人进度统计（AGENTS §4.4）。
        """
        load_visible_course(self.db, course_id, access)
        row = self._course_row(course_id)
        facts = _facts(row)
        return CoursePreviewData(
            id=facts.id,
            title=str(row["title"]),
            summary=str(row["summary"]),
            categoryId=str(row["category_id"]),
            category=_category_reference(row),
            sensitivity=facts.sensitivity,
            status=facts.status,
            version=facts.version,
            lecturer=CourseLecturerRef(
                id=facts.lecturer_id,
                displayName=str(row["lecturer_display_name"]),
            ),
            cover=cover_reference(facts),
            chapters=self._chapters(course_id, enabled_only=True),
            videos=self._videos(course_id, enabled_only=True),
            learningAssist=self._learning_assist(facts),
            auditRecords=self._audit_records(course_id),
            rejectionReason=_text(row["rejection_reason"]),
            capabilities=capabilities(access, facts),
            validVideoCount=_int(row["valid_video_count"]),
            completedVideoRecordCount=_int(row["completed_video_record_count"]),
            visibleToLearner=facts.status == "PUBLISHED",
            submittedAt=_aware(row["submitted_at"]),
            reviewedAt=_aware(row["reviewed_at"]),
            publishedAt=_aware(row["published_at"]),
        )

    # ------------------------------------------------------------------
    # 写入
    # ------------------------------------------------------------------

    def create(
        self,
        current: CurrentSession,
        access: CourseAccess,
        payload: CreateCourseRequest,
        idempotency_key: str | None,
        request_id: str,
    ) -> CourseWriteResult:
        """§9.4 创建 ``DRAFT`` 课程草稿，并按 API §2.5 实现幂等。"""
        key = _require_idempotency_key(idempotency_key)
        title = _validated_text("title", payload.title, TITLE_MIN_LENGTH, TITLE_MAX_LENGTH)
        summary = _validated_text(
            "summary", payload.summary, SUMMARY_MIN_LENGTH, SUMMARY_MAX_LENGTH
        )
        # 幂等重放必须先于分类/讲师当前状态校验：首次响应创建后，即使分类停用、
        # 目标讲师停用，相同请求仍应返回首次 201 快照而不是新的 400。
        lecturer_id = _lecturer_id_for_request(current, access, payload.lecturerId)
        fingerprint = _request_fingerprint(
            {
                "title": title,
                "categoryId": payload.categoryId,
                "summary": summary,
                "sensitivity": payload.sensitivity,
                "lecturerId": lecturer_id,
            }
        )
        user_id = current.user.id

        for attempt in range(COURSE_CREATE_DEADLOCK_ATTEMPTS):
            try:
                replayed = self._replay_or_conflict(user_id, key, fingerprint)
                if replayed is not None:
                    return replayed
                if access.is_administrator:
                    self._require_usable_lecturer(lecturer_id)
                self._require_usable_category(payload.categoryId, keeping=None)

                created_at = utc_now()
                course = Course(
                    id=str(uuid4()),
                    lecturer_id=lecturer_id,
                    category_id=payload.categoryId,
                    title=title,
                    summary=summary,
                    status="DRAFT",
                    sensitivity=payload.sensitivity,
                    approved_version=None,
                    version=0,
                    cover_status="PENDING",
                    cover_object_key=None,
                    source_video_id=None,
                    submitted_at=None,
                    reviewed_at=None,
                    rejection_reason=None,
                    published_at=None,
                    created_at=created_at,
                    updated_at=created_at,
                )
                self.db.add(course)
                self.db.flush()
                self._write_operation_log(
                    operator_id=user_id,
                    action="COURSE_CREATE",
                    target_id=course.id,
                    detail={
                        "version": int(course.version),
                        "status": "DRAFT",
                        "categoryId": payload.categoryId,
                        "lecturerId": lecturer_id,
                        "sensitivity": payload.sensitivity,
                    },
                    request_id=request_id,
                )
                detail = self._detail(course.id, access)
                self._store_idempotency(
                    user_id=user_id,
                    key=key,
                    fingerprint=fingerprint,
                    detail=detail,
                    http_status=201,
                    created_at=created_at,
                )
                # 提交也在同一映射保护内：延迟到提交阶段的数据库错误同样不得泄漏 SQL。
                self.db.commit()
            except DBAPIError as exc:
                self.db.rollback()
                if _is_deadlock(exc):
                    # 1213 会回滚整个事务。先用当前读重查幂等结果：若并发请求已提交，
                    # 直接返回首次快照；否则在有界次数内重试完整创建事务。
                    try:
                        recovered = self._replay_or_conflict(user_id, key, fingerprint)
                    except DBAPIError as replay_exc:
                        if attempt + 1 < COURSE_CREATE_DEADLOCK_ATTEMPTS:
                            continue
                        raise _mapped_or_original(replay_exc) from replay_exc
                    if recovered is not None:
                        return recovered
                    if attempt + 1 < COURSE_CREATE_DEADLOCK_ATTEMPTS:
                        continue
                recovered = self._recover_concurrent_claim(exc, user_id, key, fingerprint)
                if recovered is not None:
                    return recovered
                raise _mapped_or_original(exc) from exc
            return CourseWriteResult(detail=detail, replayed=False, http_status=201)

        raise AuthError(500, "INTERNAL_ERROR", "Course creation retry exhausted")

    def update(
        self,
        current: CurrentSession,
        access: CourseAccess,
        course_id: str,
        payload: UpdateCourseRequest,
        request_id: str,
    ) -> CourseDetailData:
        """§9.4 修改课程基本信息：状态权限、乐观锁、敏感课程清理与触发器错误映射。"""
        course = load_visible_course(self.db, course_id, access, for_update=True)
        facts = CourseFacts.from_course(course)
        assert_editable(access, facts)
        if payload.version != facts.version:
            raise _version_conflict(facts)

        next_title = (
            _validated_text("title", payload.title, TITLE_MIN_LENGTH, TITLE_MAX_LENGTH)
            if payload.title is not None
            else course.title
        )
        next_summary = (
            _validated_text("summary", payload.summary, SUMMARY_MIN_LENGTH, SUMMARY_MAX_LENGTH)
            if payload.summary is not None
            else course.summary
        )
        next_category_id = course.category_id
        if payload.categoryId is not None and payload.categoryId != course.category_id:
            # §9.4：编辑已有课程时允许保留当前已停用分类，改选分类必须选择启用分类。
            self._require_usable_category(payload.categoryId, keeping=course.category_id)
            next_category_id = payload.categoryId
        next_sensitivity = course.sensitivity
        if payload.sensitivity is not None and payload.sensitivity != course.sensitivity:
            next_sensitivity = payload.sensitivity
        next_lecturer_id = course.lecturer_id
        if (
            access.is_administrator
            and payload.lecturerId is not None
            and payload.lecturerId != course.lecturer_id
        ):
            next_lecturer_id = self._resolve_lecturer(current, access, payload.lecturerId)

        changed = _changed_fields(
            {
                "title": (course.title, next_title),
                "summary": (course.summary, next_summary),
                "categoryId": (course.category_id, next_category_id),
                "sensitivity": (course.sensitivity, next_sensitivity),
                "lecturerId": (course.lecturer_id, next_lecturer_id),
            }
        )
        if not changed:
            # 没有作者内容变化：不递增 version，也不写审核记录与操作日志。
            self.db.commit()
            return self._detail(course.id, access)

        if "sensitivity" in changed and next_sensitivity == "SENSITIVE":
            # 必须在同一条课程 UPDATE 之前清理：数据库触发器会拒绝仍存在学习辅助行、
            # AI 日志或未完成 AI 任务的课程改为 SENSITIVE。
            self._disable_generated_content(
                course.id, operator_id=current.user.id, request_id=request_id
            )

        course.title = next_title
        course.summary = next_summary
        course.category_id = next_category_id
        course.sensitivity = next_sensitivity
        course.lecturer_id = next_lecturer_id
        # 数据库要求作者内容变化时 version 恰好递增 1（COURSE_VERSION_REQUIRED）。
        course.version = facts.version + 1
        course.updated_at = utc_now()
        audit_required = access.is_administrator and facts.status == "OFFLINE"

        try:
            self.db.flush()
            if next_sensitivity == "NORMAL":
                schedule_refresh_jobs(self.db, course.id)
            if audit_required:
                self._write_audit_record(
                    course_id=course.id,
                    operator_id=current.user.id,
                    from_status=facts.status,
                    to_status=facts.status,
                    course_version=int(course.version),
                    request_id=request_id,
                )
            self._write_operation_log(
                operator_id=current.user.id,
                action="COURSE_UPDATE",
                target_id=course.id,
                detail={
                    "changedFields": changed,
                    "version": int(course.version),
                    "status": facts.status,
                    "sensitivity": next_sensitivity,
                    "auditRecordWritten": audit_required,
                },
                request_id=request_id,
            )
            # 提交阶段的数据库错误同样映射，避免延迟约束外泄为 500 或泄漏 SQL。
            self.db.commit()
        except DBAPIError as exc:
            self.db.rollback()
            raise _mapped_or_original(exc) from exc
        return self._detail(course.id, access)

    # ------------------------------------------------------------------
    # 内部实现
    # ------------------------------------------------------------------

    def _rows(
        self,
        *,
        clauses: list[str],
        params: dict[str, Any],
        limit: int | None = None,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        statement = _filtered_sql(_COURSE_SELECT, clauses, _COURSE_ORDER)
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
        facts = _facts(row)
        return CourseDetailData(
            id=facts.id,
            title=str(row["title"]),
            categoryId=str(row["category_id"]),
            category=_category_reference(row),
            summary=str(row["summary"]),
            sensitivity=facts.sensitivity,
            lecturer=CourseLecturerRef(
                id=facts.lecturer_id,
                displayName=str(row["lecturer_display_name"]),
            ),
            status=facts.status,
            version=facts.version,
            rejectionReason=_text(row["rejection_reason"]),
            cover=cover_reference(facts),
            chapters=self._chapters(course_id, enabled_only=False),
            videos=self._videos(course_id, enabled_only=False),
            learningAssist=self._learning_assist(facts),
            quiz=None,
            capabilities=capabilities(access, facts),
            submittedAt=_aware(row["submitted_at"]),
            reviewedAt=_aware(row["reviewed_at"]),
            createdAt=_aware_required(row["created_at"]),
            updatedAt=_aware_required(row["updated_at"]),
        )

    def _list_item(self, row: Mapping[str, Any], access: CourseAccess) -> ManagementCourseItem:
        facts = _facts(row)
        return ManagementCourseItem(
            courseId=facts.id,
            courseTitle=str(row["title"]),
            status=facts.status,
            sensitivity=facts.sensitivity,
            category=_category_reference(row),
            lecturer=CourseLecturerRef(
                id=facts.lecturer_id,
                displayName=str(row["lecturer_display_name"]),
            ),
            cover=cover_reference(facts),
            validVideoCount=_int(row["valid_video_count"]),
            completedVideoRecordCount=_int(row["completed_video_record_count"]),
            learnerCount=_int(row["learner_count"]),
            submittedAt=_aware(row["submitted_at"]),
            reviewedAt=_aware(row["reviewed_at"]),
            rejectionReason=_text(row["rejection_reason"]),
            version=facts.version,
            updatedAt=_aware_required(row["updated_at"]),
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
                sortOrder=_int(row["sort_order"]),
                enabled=_bool(row["enabled"]),
                version=_int(row["version"]),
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
                sizeBytes=_int(row["size_bytes"]),
                durationSec=_optional_int(row["duration_sec"]),
                width=_optional_int(row["width"]),
                height=_optional_int(row["height"]),
                status=cast(VideoStatus, str(row["status"])),
                enabled=_bool(row["enabled"]),
                sortOrder=_int(row["sort_order"]),
                version=_int(row["version"]),
                failureReason=_text(row["failure_reason"]),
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
                fromStatus=_status(row["from_status"]),
                toStatus=cast(CourseStatus, str(row["to_status"])),
                reason=_text(row["reason"]),
                courseVersion=_int(row["course_version"]),
                createdAt=_aware_required(row["created_at"]),
            )
            for row in rows
        ]

    def _learning_assist(self, facts: CourseFacts) -> CourseLearningAssistData:
        """§5.7 学习辅助状态：敏感课程恒为 ``DISABLED``，不读取生成内容。"""
        stored: str | None = None
        if facts.sensitivity != "SENSITIVE":
            row = (
                self.db.execute(
                    text(
                        "SELECT status FROM learning_assist_contents WHERE course_id = :course_id"
                    ),
                    {"course_id": facts.id},
                )
                .mappings()
                .first()
            )
            stored = None if row is None else str(row["status"])
        return CourseLearningAssistData(status=learning_assist_status(facts.sensitivity, stored))

    def _disable_generated_content(
        self, course_id: str, *, operator_id: str, request_id: str
    ) -> None:
        """课程改为 ``SENSITIVE`` 时的同事务清理（API §9.4、数据库设计 §4.5）。

        只处理数据库侧：取消未完成的学习辅助/AI 任务，删除学习辅助行与 AI 问答日志，
        并登记 ``derived/`` 待清理对象。实际删除由 Worker 异步执行，API 请求线程不访问
        对象存储；课程行锁保证 Worker 的外发/写入与本次切换串行。
        """
        now = utc_now()
        run_mapped_write(
            self.db,
            """
UPDATE media_jobs
   SET status = 'CANCELLED',
       started_at = COALESCE(started_at, :now),
       finished_at = :now
 WHERE status IN ('PENDING', 'RUNNING', 'RETRY_WAIT')
   AND type IN ('ASR', 'SUMMARY', 'PREDEFINED_QA', 'LEARNING_ASSIST')
   AND (course_id = :course_id
        OR (video_id IS NOT NULL AND EXISTS (
             SELECT 1 FROM videos v
             JOIN course_chapters ch ON ch.id = v.chapter_id
            WHERE v.id = media_jobs.video_id AND ch.course_id = :course_id
        )))
""",
            {"course_id": course_id, "now": now},
        )
        run_mapped_write(
            self.db,
            "DELETE FROM learning_assist_contents WHERE course_id = :course_id",
            {"course_id": course_id},
        )
        run_mapped_write(
            self.db,
            "DELETE FROM ai_question_logs WHERE course_id = :course_id",
            {"course_id": course_id},
        )
        video_ids = self.db.execute(
            text(
                "SELECT v.id FROM videos v JOIN course_chapters ch ON ch.id = v.chapter_id"
                " WHERE ch.course_id = :course_id"
            ),
            {"course_id": course_id},
        ).scalars()
        derived_keys = {
            f"derived/{course_id}/summary.json",
            f"derived/{course_id}/predefined-qa.json",
        }
        derived_keys.update(
            key
            for video_id in video_ids
            for key in derived_object_keys(course_id, str(video_id))
        )
        self._write_operation_log(
            operator_id=operator_id,
            action="COURSE_SENSITIVE_CLEANUP",
            target_id=course_id,
            detail={
                "courseId": course_id,
                "derivedObjectKeys": sorted(derived_keys),
                "retryable": True,
                "storageDeleted": False,
            },
            request_id=request_id,
        )

    def _require_usable_category(self, category_id: str, *, keeping: str | None) -> None:
        """分类必须存在；新建或改选必须落在启用分类上（保留原停用分类除外）。"""
        row = lock_category_row(self.db, category_id)
        if row is None:
            raise validation_error("categoryId", "Category does not exist")
        if not _bool(row["enabled"]) and category_id != keeping:
            raise validation_error("categoryId", "Category is disabled and cannot be selected")

    def _resolve_lecturer(
        self, current: CurrentSession, access: CourseAccess, requested: str | None
    ) -> str:
        """规范化管理员指定的讲师，并校验账号当前可用状态。"""
        lecturer_id = _lecturer_id_for_request(current, access, requested)
        self._require_usable_lecturer(lecturer_id)
        return lecturer_id

    def _require_usable_lecturer(self, lecturer_id: str) -> None:
        row = (
            self.db.execute(
                text(
                    "SELECT u.status,"
                    " EXISTS(SELECT 1 FROM user_roles ur"
                    "           JOIN roles r ON r.id = ur.role_id"
                    "          WHERE ur.user_id = u.id AND r.code = 'lecturer') AS is_lecturer"
                    " FROM users u WHERE u.id = :lecturer_id"
                ),
                {"lecturer_id": lecturer_id},
            )
            .mappings()
            .first()
        )
        if row is None:
            raise validation_error("lecturerId", "Lecturer does not exist")
        if str(row["status"]) != "ENABLED":
            raise validation_error("lecturerId", "Lecturer account is disabled")
        if not _bool(row["is_lecturer"]):
            raise validation_error("lecturerId", "Target user is not a lecturer")

    def _replay_or_conflict(
        self, user_id: str, key: str, fingerprint: str
    ) -> CourseWriteResult | None:
        """按 §2.5 处理已存在的幂等记录：相同请求返回首次结果，不同请求 ``409``。"""
        row = (
            self.db.execute(
                text(
                    "SELECT id, request_hash, response_snapshot, expires_at"
                    " FROM idempotency_keys"
                    " WHERE user_id = :user_id AND path = :path AND idempotency_key = :key"
                    " FOR UPDATE"
                ),
                {"user_id": user_id, "path": IDEMPOTENCY_PATH, "key": key},
            )
            .mappings()
            .first()
        )
        if row is None:
            return None
        expires_at = row["expires_at"]
        if isinstance(expires_at, datetime) and expires_at <= utc_now():
            # 已过保留期：旧记录不再代表首次结果，删除后按新请求执行。
            run_mapped_write(
                self.db,
                "DELETE FROM idempotency_keys WHERE id = :id",
                {"id": str(row["id"])},
            )
            return None
        if str(row["request_hash"]) != fingerprint:
            raise AuthError(
                409,
                "IDEMPOTENCY_CONFLICT",
                "Idempotency key was already used with a different request",
            )
        snapshot = json.loads(str(row["response_snapshot"]))
        if isinstance(snapshot, dict) and "detail" in snapshot:
            detail = CourseDetailData.model_validate(snapshot["detail"])
            stored_status = snapshot.get("httpStatus", 200)
        else:
            detail = CourseDetailData.model_validate(snapshot)
            stored_status = 200
        return CourseWriteResult(
            detail=detail,
            replayed=True,
            http_status=int(str(stored_status)),
        )

    def _store_idempotency(
        self,
        *,
        user_id: str,
        key: str,
        fingerprint: str,
        detail: CourseDetailData,
        http_status: int,
        created_at: datetime,
    ) -> None:
        run_mapped_write(
            self.db,
            """
INSERT INTO idempotency_keys
       (id, user_id, path, idempotency_key, request_hash, response_snapshot, created_at, expires_at)
VALUES (:id, :user_id, :path, :key, :request_hash, :response_snapshot, :created_at, :expires_at)
""",
            {
                "id": str(uuid4()),
                "user_id": user_id,
                "path": IDEMPOTENCY_PATH,
                "key": key,
                "request_hash": fingerprint,
                "response_snapshot": json.dumps(
                    {
                        "httpStatus": http_status,
                        "detail": detail.model_dump(mode="json"),
                    },
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
                "created_at": created_at,
                "expires_at": created_at + IDEMPOTENCY_RETENTION,
            },
        )

    def _recover_concurrent_claim(
        self, exc: DBAPIError, user_id: str, key: str, fingerprint: str
    ) -> CourseWriteResult | None:
        """并发写入命中 ``uk_idempotency_scope`` 时改用首次结果，或按不同请求返回 ``409``。"""
        if not _is_duplicate_key(exc):
            return None
        self.db.rollback()
        try:
            return self._replay_or_conflict(user_id, key, fingerprint)
        except AuthError:
            raise
        except DBAPIError as retry_exc:
            raise _mapped_or_original(retry_exc) from retry_exc

    def _write_operation_log(
        self,
        *,
        operator_id: str,
        action: str,
        target_id: str,
        detail: dict[str, Any],
        request_id: str,
    ) -> None:
        run_mapped_write(
            self.db,
            """
INSERT INTO operation_logs
       (id, operator_id, action, target_type, target_id, detail_json, request_id, created_at)
VALUES (:id, :operator_id, :action, 'course', :target_id, :detail_json, :request_id, :created_at)
""",
            {
                "id": str(uuid4()),
                "operator_id": operator_id,
                "action": action,
                "target_id": target_id,
                "detail_json": json.dumps(detail, ensure_ascii=False, separators=(",", ":")),
                "request_id": request_id[:64],
                "created_at": utc_now(),
            },
        )

    def _write_audit_record(
        self,
        *,
        course_id: str,
        operator_id: str,
        from_status: str,
        to_status: str,
        course_version: int,
        request_id: str,
    ) -> None:
        run_mapped_write(
            self.db,
            """
INSERT INTO course_audit_records
       (id, course_id, operator_id, action, from_status, to_status, reason,
        course_version, request_id, created_at)
VALUES (:id, :course_id, :operator_id, 'EDIT', :from_status, :to_status, NULL,
        :course_version, :request_id, :created_at)
""",
            {
                "id": str(uuid4()),
                "course_id": course_id,
                "operator_id": operator_id,
                "from_status": from_status,
                "to_status": to_status,
                "course_version": course_version,
                "request_id": request_id[:64],
                "created_at": utc_now(),
            },
        )


def lock_category_row(db: Session, category_id: str) -> Mapping[str, Any] | None:
    """以当前读锁定分类行，避免提交/审核沿用 REPEATABLE READ 旧快照。

    MariaDB 在行已随并发事务变化时可能对锁定读返回 1020；该错误只回滚当前语句，
    重试一次即可取得最新版本并继续持有共享锁。
    """
    for attempt in range(2):
        try:
            return cast(
                "Mapping[str, Any] | None",
                db.execute(
                    text(
                        "SELECT id, name, enabled FROM course_categories"
                        " WHERE id = :category_id LOCK IN SHARE MODE"
                    ),
                    {"category_id": category_id},
                )
                .mappings()
                .first(),
            )
        except DBAPIError as exc:
            if attempt == 0 and _is_record_changed(exc):
                continue
            raise
    return None


def run_mapped_write(db: Session, statement: str, params: dict[str, Any]) -> int:
    """执行一条参数化写语句，并把数据库 SIGNAL/CHECK 映射为 §16 业务错误。

    P0-06A 与 P0-09B 复用这里，保证所有课程写路径的触发器错误口径一致。
    """
    try:
        result = db.execute(text(statement), params)
    except DBAPIError as exc:
        mapped = translate_db_error(exc)
        if mapped is not None:
            raise mapped from exc
        raise
    rowcount = cast("CursorResult[Any]", result).rowcount
    return int(rowcount or 0)


def _filtered_sql(select_statement: str, clauses: list[str], order: str) -> str:
    if not clauses:
        return f"{select_statement} {order}".strip()
    joined = " AND ".join(_FILTER_CLAUSES[name] for name in clauses)
    return f"{select_statement} WHERE {joined} {order}".strip()


def _count_sql(clauses: list[str]) -> str:
    base = (
        "SELECT COUNT(*) AS total_count FROM courses c"
        " JOIN users lecturer ON lecturer.id = c.lecturer_id"
        " JOIN course_categories category ON category.id = c.category_id"
    )
    return _filtered_sql(base, clauses, "")


def _lecturer_id_for_request(
    current: CurrentSession, access: CourseAccess, requested: str | None
) -> str:
    """只规范化请求中的讲师归属，不读取或校验讲师当前状态。"""
    if not access.is_administrator:
        return current.user.id
    if requested is None:
        raise validation_error("lecturerId", "Administrator must assign a lecturer")
    return requested


def _require_idempotency_key(value: str | None) -> str:
    key = value.strip() if isinstance(value, str) else ""
    if not 1 <= len(key) <= IDEMPOTENCY_KEY_MAX_LENGTH:
        raise AuthError(
            400,
            "INVALID_REQUEST",
            "Idempotency-Key header is required for this operation",
        )
    return key


def _request_fingerprint(body: dict[str, Any]) -> str:
    canonical = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _validated_text(field: str, value: str, minimum: int, maximum: int) -> str:
    normalized = value.strip()
    if not minimum <= len(normalized) <= maximum:
        raise validation_error(
            field, f"{field} must be between {minimum} and {maximum} characters"
        )
    return normalized


def _changed_fields(pairs: Mapping[str, tuple[Any, Any]]) -> list[str]:
    return [name for name, (before, after) in pairs.items() if before != after]


def _version_conflict(facts: CourseFacts) -> AuthError:
    return AuthError(
        409,
        "VERSION_CONFLICT",
        "Course has been modified",
        data={"version": facts.version, "status": facts.status},
    )


def _escape_like(value: str) -> str:
    escaped = value
    for character in ("!", "%", "_"):
        escaped = escaped.replace(character, f"!{character}")
    return escaped


def _is_duplicate_key(exc: DBAPIError) -> bool:
    args = getattr(exc.orig, "args", ())
    if args and str(args[0]) in {"1062", "23000"}:
        return True
    return "Duplicate entry" in str(exc)


def _is_deadlock(exc: DBAPIError) -> bool:
    args = getattr(exc.orig, "args", ())
    if args and str(args[0]) == "1213":
        return True
    return "Deadlock found" in str(exc)


def _is_record_changed(exc: DBAPIError) -> bool:
    args = getattr(exc.orig, "args", ())
    if args and str(args[0]) == "1020":
        return True
    return "Record has changed since last read" in str(exc)


def _mapped_or_original(exc: DBAPIError) -> BaseException:
    return translate_db_error(exc) or exc


def _facts(row: Mapping[str, Any]) -> CourseFacts:
    return CourseFacts.from_row(row)


def _category_reference(row: Mapping[str, Any]) -> CourseCategoryRef:
    return category_reference(
        str(row["category_id"]),
        str(row["category_name"]),
        row["category_enabled"],
    )


def _int(value: object) -> int:
    return int(str(value))


def _optional_int(value: object) -> int | None:
    return None if value is None else int(str(value))


def _bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    return str(value) in {"1", "True", "true"}


def _text(value: object) -> str | None:
    return None if value is None else str(value)


def _status(value: object) -> CourseStatus | None:
    return None if value is None else cast("CourseStatus", str(value))


def _aware(value: object) -> datetime | None:
    if not isinstance(value, datetime):
        return None
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _aware_required(value: object) -> datetime:
    aware = _aware(value)
    if aware is None:
        raise AuthError(500, "INTERNAL_ERROR", "Course row is missing a timestamp")
    return aware
