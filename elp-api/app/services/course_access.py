"""课程授权、可读性与数据库错误映射（P0-04B，API 设计 §3.1、§3.2、§5.3、§5.6、§5.7、§16）。

本模块只回答三个问题，供 `app.services.courses` 与后续课程相关卡片复用：

1. 当前用户能不能在课程管理模块里看到/编辑这门课程（角色 + 资源归属 + 资源状态）。
   不可见的非公开资源统一 ``404 COURSE_NOT_FOUND``，模块无权访问统一 ``403 FORBIDDEN``，
   两者不得互相替代（AGENTS §4.1）。
2. 响应可以出现哪些能力标记（``capabilities``）、封面占位结构和学习辅助状态。
   ``canSubmit`` 只表达“状态与归属允许提交”；发布门槛由 P0-09A 在提交事务内复核
   （API §9.5 明确前端预校验不能替代服务端校验），本模块不复制发布条件。
3. 数据库 ``SIGNAL SQLSTATE '45000'`` 的固定字面量如何映射为 HTTP 状态与 §16 业务码，
   使触发器错误成为可预期的 ``409`` 契约，而不是泄漏 SQL 的 ``500``。

分类模型归 P0-04A、章节与视频模型归 P0-06A：本模块不导入它们，需要跨表读取时只使用
参数化 SQL，也禁止用 ``FOREIGN_KEY_CHECKS`` 绕过数据库约束。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, cast

from sqlalchemy import select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core import security
from app.core.config import get_settings
from app.models.course import Course
from app.schemas.course import (
    CourseCapabilities,
    CourseCategoryRef,
    CourseCoverData,
    CourseSensitivity,
    CourseStatus,
    CoverStatus,
    LearningAssistStatus,
)
from app.services.cover_tokens import signed_cover_url
from app.services.permissions import permissions_for_roles
from app.services.session import AuthError, CurrentSession

ManageScope = Literal["own", "all"]

# 数据库触发器 SIGNAL 的固定字面量 -> (HTTP 状态, API §16 业务码)。
# 未列出的驱动错误不在这里猜测，继续抛给全局处理器返回 500，绝不回显 SQL 或堆栈。
DB_SIGNAL_ERRORS: dict[str, tuple[int, str]] = {
    "COURSE_HAS_LEARNING_HISTORY": (409, "COURSE_HAS_LEARNING_HISTORY"),
    # 章节/视频删除守卫触发器的专用信号（封面源视频等无课程级学习记录的路径可达）。
    # API §16 未定义专用码，按同语义域映射到既有 409 业务码。
    "CHAPTER_HAS_LEARNING_HISTORY": (409, "COURSE_HAS_LEARNING_HISTORY"),
    "VIDEO_HAS_LEARNING_HISTORY": (409, "COURSE_HAS_LEARNING_HISTORY"),
    "COURSE_CONTENT_LOCKED": (409, "COURSE_CONTENT_LOCKED"),
    "INVALID_COURSE_TRANSITION": (409, "INVALID_STATE_TRANSITION"),
    "INVALID_COURSE_STATUS": (409, "INVALID_STATE_TRANSITION"),
    "COURSE_NOT_APPROVED": (409, "INVALID_STATE_TRANSITION"),
    "COURSE_APPROVAL_VERSION_MISMATCH": (409, "INVALID_STATE_TRANSITION"),
    "RESOURCE_SCOPE_IMMUTABLE": (409, "INVALID_STATE_TRANSITION"),
    "AUDIT_RECORD_APPEND_ONLY": (409, "INVALID_STATE_TRANSITION"),
    "SENSITIVE_AI_FORBIDDEN": (409, "INVALID_STATE_TRANSITION"),
    "COURSE_AUDIT_VERSION_MISMATCH": (409, "VERSION_CONFLICT"),
    "INVALID_COURSE_VERSION": (409, "VERSION_CONFLICT"),
    "COURSE_VERSION_REQUIRED": (409, "VERSION_CONFLICT"),
    "COVER_SOURCE_MISMATCH": (409, "COURSE_CONTENT_LOCKED"),
    "COVER_SOURCE_NOT_READY": (409, "COURSE_CONTENT_LOCKED"),
    "COURSE_NOT_READY": (422, "COURSE_NOT_READY"),
    # 视频冻结不变量（READY 后时长/宽高/就绪态不可变）：§4.3 与 §4.2 的兜底，映射到内容锁定。
    "VIDEO_READY_IMMUTABLE": (409, "COURSE_CONTENT_LOCKED"),
    "VIDEO_DURATION_IMMUTABLE": (409, "COURSE_CONTENT_LOCKED"),
    "VIDEO_DIMENSIONS_IMMUTABLE": (409, "COURSE_CONTENT_LOCKED"),
    "VIDEO_METADATA_REQUIRED": (422, "COURSE_NOT_READY"),
    # 进度与完成状态单调性：客户端并发或过期写入，语义等同版本/序号冲突。
    "VIDEO_PROGRESS_MONOTONIC": (409, "VERSION_CONFLICT"),
    "VIDEO_PROGRESS_SCOPE_IMMUTABLE": (409, "SEQUENCE_CONFLICT"),
    "VIDEO_COMPLETION_MONOTONIC": (409, "VERSION_CONFLICT"),
    "COURSE_COMPLETION_MONOTONIC": (409, "VERSION_CONFLICT"),
    "COURSE_COMPLETION_PRECONDITION": (422, "COURSE_NOT_READY"),
    "COURSE_LEARNING_MONOTONIC": (409, "VERSION_CONFLICT"),
    "COURSE_LEARNING_REQUIRES_UPDATE": (409, "VERSION_CONFLICT"),
    "COURSE_STARTED_AT_IMMUTABLE": (409, "INVALID_STATE_TRANSITION"),
    "PROGRESS_EVENTS_APPEND_ONLY": (409, "INVALID_STATE_TRANSITION"),
    "PROGRESS_RESOURCE_MISMATCH": (409, "SEQUENCE_CONFLICT"),
    # 学习会话不变量：活动会话唯一性与跨会话写入统一按会话被替代处理，客户端重新建会话。
    "LEARNING_SESSION_ACTIVE_CONFLICT": (409, "SESSION_SUPERSEDED"),
    "LEARNING_SESSION_KEY_ACTIVE": (409, "SESSION_SUPERSEDED"),
    "LEARNING_SESSION_SUPERSESSION_MISMATCH": (409, "SESSION_SUPERSEDED"),
    "LEARNING_SESSION_EXPIRED": (409, "SESSION_SUPERSEDED"),
    "LEARNING_SESSION_EXPIRY_REGRESSION": (409, "VERSION_CONFLICT"),
    "LEARNING_SESSION_IMMUTABLE": (409, "INVALID_STATE_TRANSITION"),
    "LEARNING_SESSION_SCOPE_IMMUTABLE": (409, "INVALID_STATE_TRANSITION"),
    "LEARNING_SESSION_VIDEO_MISMATCH": (409, "INVALID_STATE_TRANSITION"),
    "INVALID_LEARNING_SESSION_TRANSITION": (409, "INVALID_STATE_TRANSITION"),
    # 媒体任务状态机兜底。
    "INVALID_MEDIA_JOB_TRANSITION": (409, "INVALID_STATE_TRANSITION"),
    "MEDIA_JOB_ATTEMPT_INVALID": (409, "INVALID_STATE_TRANSITION"),
    "MEDIA_JOB_DUPLICATE": (409, "INVALID_STATE_TRANSITION"),
    "MEDIA_JOB_SCOPE_IMMUTABLE": (409, "INVALID_STATE_TRANSITION"),
    "MEDIA_JOB_SCOPE_MISMATCH": (409, "INVALID_STATE_TRANSITION"),
    "MEDIA_JOB_TERMINAL_IMMUTABLE": (409, "INVALID_STATE_TRANSITION"),
    # 评论回复层级与归属兜底。
    "REPLY_OWNER_MISMATCH": (409, "INVALID_STATE_TRANSITION"),
    # 测验快照与作答归属兜底。
    "QUIZ_ANSWER_SCOPE_IMMUTABLE": (409, "QUIZ_SNAPSHOT_CONFLICT"),
    "QUIZ_ANSWER_SCOPE_MISMATCH": (409, "QUIZ_SNAPSHOT_CONFLICT"),
    "QUIZ_ANSWER_SNAPSHOT_MISMATCH": (409, "QUIZ_SNAPSHOT_CONFLICT"),
    "QUIZ_ATTEMPT_SNAPSHOT_LOCKED": (409, "QUIZ_SNAPSHOT_CONFLICT"),
    "QUIZ_OPTION_SCOPE_IMMUTABLE": (409, "QUIZ_SNAPSHOT_CONFLICT"),
    "QUIZ_QUESTION_SCOPE_IMMUTABLE": (409, "QUIZ_SNAPSHOT_CONFLICT"),
    "QUIZ_OPTION_MISMATCH": (409, "QUIZ_ANSWER_INVALID"),
    "QUIZ_SCORE_INVALID": (409, "QUIZ_SCORE_INVALID"),
    "QUIZ_OPTION_HAS_ACTIVE_ATTEMPTS": (409, "QUIZ_HAS_ACTIVE_ATTEMPTS"),
    "QUIZ_QUESTION_HAS_ACTIVE_ATTEMPTS": (409, "QUIZ_HAS_ACTIVE_ATTEMPTS"),
    "SUBMITTED_ANSWER_LOCKED": (409, "ATTEMPT_ALREADY_SUBMITTED"),
    "SUBMITTED_ATTEMPT_LOCKED": (409, "ATTEMPT_ALREADY_SUBMITTED"),
    "SUBMITTED_ATTEMPT_ANSWERS_REQUIRED": (409, "ATTEMPT_ANSWERS_REQUIRED"),
    # 会话替代与课程发布状态兜底（与 §4.4 的运行时错误码同名同义）。
    "SESSION_SUPERSEDED": (409, "SESSION_SUPERSEDED"),
    "COURSE_NOT_PUBLISHED": (409, "COURSE_NOT_PUBLISHED"),
}

SIGNAL_MESSAGES: dict[str, str] = {
    "COURSE_HAS_LEARNING_HISTORY": "Course already has learning records",
    "CHAPTER_HAS_LEARNING_HISTORY": "Course already has learning records",
    "VIDEO_HAS_LEARNING_HISTORY": "Course already has learning records",
    "COURSE_CONTENT_LOCKED": "Course content is locked in the current state",
    "INVALID_STATE_TRANSITION": "Course state does not allow this operation",
    "VERSION_CONFLICT": "Course has been modified",
    "COURSE_NOT_READY": "Course does not satisfy review requirements",
    "SESSION_SUPERSEDED": "Learning session is no longer active",
    "SEQUENCE_CONFLICT": "Progress event sequence conflicts with the server",
    "QUIZ_SNAPSHOT_CONFLICT": "Quiz snapshot has changed",
    "QUIZ_HAS_ACTIVE_ATTEMPTS": "Quiz item already has active attempts",
    "ATTEMPT_ALREADY_SUBMITTED": "Quiz attempt is already submitted",
    "COURSE_NOT_PUBLISHED": "Course is not published",
}

# §5.3 状态表：讲师可编辑本人 DRAFT/REJECTED；管理员额外可编辑 OFFLINE；
# PENDING_REVIEW/PUBLISHED 作者内容锁定。
LECTURER_EDITABLE_STATUSES: frozenset[CourseStatus] = frozenset({"DRAFT", "REJECTED"})
ADMIN_EDITABLE_STATUSES: frozenset[CourseStatus] = frozenset({"DRAFT", "REJECTED", "OFFLINE"})
CONTENT_LOCKED_STATUSES: frozenset[CourseStatus] = frozenset({"PENDING_REVIEW", "PUBLISHED"})
LECTURER_SUBMITTABLE_STATUSES: frozenset[CourseStatus] = frozenset({"DRAFT", "REJECTED"})


@dataclass(frozen=True)
class CourseAccess:
    """当前用户在课程管理模块内的授权范围。

    ``scope == "all"`` 表示管理员全量（``course:manage:all``），``"own"`` 表示讲师本人课程
    （``course:manage:own``）。解析阶段已保证至少持有其一，下游不再重复判断模块权限。
    """

    user_id: str
    scope: ManageScope
    permissions: frozenset[str]

    @property
    def is_administrator(self) -> bool:
        return self.scope == "all"

    @property
    def can_create_courses(self) -> bool:
        return "course:create" in self.permissions

    def owns(self, course: CourseFacts) -> bool:
        return course.lecturer_id == self.user_id


@dataclass(frozen=True)
class CourseFacts:
    """能力与状态判定所需的最小课程事实，避免为聚合查询建立第二套 ORM 模型。"""

    id: str
    lecturer_id: str
    status: CourseStatus
    sensitivity: CourseSensitivity
    version: int
    cover_status: str
    published_at: datetime | None
    cover_object_key: str | None = None
    source_video_id: str | None = None

    @classmethod
    def from_course(cls, course: Course) -> CourseFacts:
        return cls(
            id=course.id,
            lecturer_id=course.lecturer_id,
            status=course.status,  # type: ignore[arg-type]
            sensitivity=course.sensitivity,  # type: ignore[arg-type]
            version=int(course.version),
            cover_status=str(course.cover_status),
            published_at=course.published_at,
            cover_object_key=course.cover_object_key,
            source_video_id=course.source_video_id,
        )

    @classmethod
    def from_row(cls, row: Mapping[str, object]) -> CourseFacts:
        published_at = row.get("published_at")
        return cls(
            id=str(row["id"]),
            lecturer_id=str(row["lecturer_id"]),
            status=str(row["status"]),  # type: ignore[arg-type]
            sensitivity=str(row["sensitivity"]),  # type: ignore[arg-type]
            version=int(str(row["version"])),
            cover_status=str(row["cover_status"]),
            published_at=published_at if isinstance(published_at, datetime) else None,
            cover_object_key=(
                None if row.get("cover_object_key") is None else str(row["cover_object_key"])
            ),
            source_video_id=(
                None if row.get("source_video_id") is None else str(row["source_video_id"])
            ),
        )


def resolve_access(current: CurrentSession) -> CourseAccess:
    """Resolve the course-management scope or raise ``403 FORBIDDEN``."""
    permissions = frozenset(permissions_for_roles(_role_codes(current)))
    if "course:manage:all" in permissions:
        scope: ManageScope = "all"
    elif "course:manage:own" in permissions:
        scope = "own"
    else:
        raise AuthError(
            403,
            "FORBIDDEN",
            "Missing required permission: course:manage:own or course:manage:all",
        )
    return CourseAccess(user_id=current.user.id, scope=scope, permissions=permissions)


def require_dashboard_access(current: CurrentSession) -> CourseAccess:
    """教学工作台只统计讲师本人课程；纯管理员使用平台工作台契约（P0-18A）。"""
    permissions = frozenset(permissions_for_roles(_role_codes(current)))
    if "course:manage:own" not in permissions:
        raise AuthError(403, "FORBIDDEN", "Missing required permission: course:manage:own")
    return CourseAccess(user_id=current.user.id, scope="own", permissions=permissions)


def require_create_permission(current: CurrentSession) -> CourseAccess:
    """创建课程要求 ``course:create``；范围决定 ``lecturerId`` 是否可信。"""
    access = resolve_access(current)
    if not access.can_create_courses:
        raise AuthError(403, "FORBIDDEN", "Missing required permission: course:create")
    return access


def _role_codes(current: CurrentSession) -> Sequence[str]:
    return [role.code for role in current.user.roles]


def course_not_found() -> AuthError:
    return AuthError(404, "COURSE_NOT_FOUND", "Course not found")


def validation_error(field: str, message: str) -> AuthError:
    return AuthError(
        400,
        "VALIDATION_ERROR",
        "Request validation failed",
        errors=((field, message),),
    )


def load_visible_course(
    db: Session,
    course_id: str,
    access: CourseAccess,
    *,
    for_update: bool = False,
) -> Course:
    """Load a course for the management module, hiding resources the actor may not manage.

    讲师访问他人课程：非公开状态返回 ``404 COURSE_NOT_FOUND``（不暴露是否存在），
    他人已发布课程返回 ``403 FORBIDDEN``（课程本身公开，但不属于该讲师的管理范围）。
    """
    stmt = select(Course).where(Course.id == course_id)
    if for_update:
        stmt = stmt.with_for_update()
    course = db.scalar(stmt)
    if course is None:
        raise course_not_found()
    if access.is_administrator:
        return course
    if course.lecturer_id == access.user_id:
        return course
    if course.status == "PUBLISHED":
        raise AuthError(403, "FORBIDDEN", "Course belongs to another lecturer")
    raise course_not_found()


def may_edit(access: CourseAccess, course: CourseFacts) -> bool:
    if not access.is_administrator and not access.owns(course):
        return False
    if access.is_administrator:
        return course.status in ADMIN_EDITABLE_STATUSES
    return course.status in LECTURER_EDITABLE_STATUSES


def assert_editable(access: CourseAccess, course: CourseFacts) -> None:
    """状态与归属共同决定能否编辑：内容锁 ``COURSE_CONTENT_LOCKED``、越权 ``404``。"""
    if not access.is_administrator and not access.owns(course):
        raise course_not_found()
    if course.status in CONTENT_LOCKED_STATUSES:
        raise AuthError(
            409,
            "COURSE_CONTENT_LOCKED",
            SIGNAL_MESSAGES["COURSE_CONTENT_LOCKED"],
            data={"version": course.version, "status": course.status},
        )
    if course.status == "OFFLINE" and not access.is_administrator:
        # OFFLINE 的内容可编辑（管理员可编辑），讲师被挡是权限规则而不是状态锁。
        raise AuthError(403, "FORBIDDEN", "Only administrators may edit an offline course")


def capabilities(access: CourseAccess, course: CourseFacts) -> CourseCapabilities:
    """§9.4 管理能力标记；P1 功能不会因此出现在首版页面上。"""
    manageable = access.is_administrator or access.owns(course)
    if access.is_administrator:
        submittable = course.status in {*LECTURER_SUBMITTABLE_STATUSES, "OFFLINE"}
    else:
        submittable = manageable and course.status in LECTURER_SUBMITTABLE_STATUSES
    stats_allowed = (
        manageable
        and "stats:own-courses" in access.permissions
        and course.published_at is not None
    )
    return CourseCapabilities(
        canEdit=may_edit(access, course),
        canSubmit=submittable,
        canPreview=manageable,
        canViewStats=stats_allowed,
        canManageQuiz=manageable and "quiz:manage:own" in access.permissions,
    )


def cover_reference(course: CourseFacts) -> CourseCoverData:
    """按状态返回占位图或绑定课程/对象/来源/版本的鉴权封面 URL。"""
    return CourseCoverData(
        status=cast(CoverStatus, course.cover_status),
        url=signed_cover_url(
            status=course.cover_status,
            course_id=course.id,
            object_key=course.cover_object_key,
            source_video_id=course.source_video_id,
            course_version=course.version,
            secret=security.auth_key(get_settings().auth_signing_secret),
        ),
    )


def category_reference(category_id: str, name: str, enabled: object) -> CourseCategoryRef:
    """把参数化 SQL 读到的分类列转成分类引用（不依赖 P0-04A 的模型）。"""
    return CourseCategoryRef(
        id=category_id,
        name=name,
        enabled=str(enabled) in {"1", "True", "true"} or enabled is True,
    )


def learning_assist_status(sensitivity: str, stored_status: str | None) -> LearningAssistStatus:
    """§5.7 学习辅助状态：敏感课程恒为 ``DISABLED``，未生成过视为 ``PENDING``。"""
    if sensitivity == "SENSITIVE":
        return "DISABLED"
    if stored_status is None:
        return "PENDING"
    allowed: tuple[LearningAssistStatus, ...] = (
        "PENDING",
        "PROCESSING",
        "READY",
        "EMPTY",
        "FAILED",
    )
    return stored_status if stored_status in allowed else "PENDING"


def translate_db_error(exc: DBAPIError) -> AuthError | None:
    """Map a ``SIGNAL SQLSTATE '45000'`` literal or a named course constraint onto §16.

    返回 ``None`` 表示这不是已知业务约束，调用方应继续抛出原异常，由全局处理器统一回答
    ``500 INTERNAL_ERROR``，不回显 SQL、堆栈或内部地址。
    """
    signal_code = extract_signal_code(exc)
    if signal_code is None:
        return None
    status, code = DB_SIGNAL_ERRORS[signal_code]
    return AuthError(status, code, SIGNAL_MESSAGES.get(code, "Course state conflict"))


def extract_signal_code(exc: BaseException) -> str | None:
    """Read the fixed literal MESSAGE_TEXT that canonical triggers raise with SQLSTATE 45000.

    只检查驱动消息，不扫描 SQL 文本：SQL 语句里出现同名字面量不会被误判成业务 SIGNAL。
    """
    orig = getattr(exc, "orig", exc)
    args = tuple(getattr(orig, "args", ()) or ())
    if len(args) >= 2:
        literal = str(args[1]).strip()
        if literal in DB_SIGNAL_ERRORS:
            return literal
    message = str(orig)
    for token in DB_SIGNAL_ERRORS:
        if token in message:
            return token
    return None


def _error_text(exc: BaseException) -> str:
    orig = getattr(exc, "orig", exc)
    parts: list[str] = [str(orig)]
    parts.extend(str(arg) for arg in getattr(orig, "args", ()) or ())
    sqlstate = getattr(orig, "sqlstate", None)
    if sqlstate is not None:
        parts.append(str(sqlstate))
    return " ".join(parts)
