"""课程管理领域共享常量、锁读与行转换辅助函数。"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from sqlalchemy import text
from sqlalchemy.engine import CursorResult
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.schemas.course import (
    CourseCategoryRef,
    CourseDetailData,
    CourseStatus,
)
from app.services.course_access import (
    CourseAccess,
    CourseFacts,
    category_reference,
    translate_db_error,
    validation_error,
)
from app.services.session import AuthError, CurrentSession

IDEMPOTENCY_PATH = "/management/courses"
IDEMPOTENCY_KEY_MAX_LENGTH = 128
IDEMPOTENCY_RETENTION = timedelta(hours=24)
RECENT_COURSE_LIMIT = 5
AUDIT_RECORD_LIMIT = 50
COURSE_CREATE_DEADLOCK_ATTEMPTS = 3

# 列表与详情共用同一读取模型：课程作者字段 + 分类/讲师引用 + 聚合数量（无完成百分比）。
COURSE_SELECT_SQL = """
SELECT c.id, c.lecturer_id, c.category_id, c.title, c.summary, c.status,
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

FILTER_CLAUSES: dict[str, str] = {
    "ownCourses": "c.lecturer_id = :scope_lecturer_id",
    "lecturerId": "c.lecturer_id = :filter_lecturer_id",
    "keyword": "c.title LIKE :filter_keyword ESCAPE '!'",
    "categoryId": "c.category_id = :filter_category_id",
    "status": "c.status = :filter_status",
    "submittedFrom": "c.submitted_at >= :filter_submitted_from",
    "submittedTo": "c.submitted_at <= :filter_submitted_to",
    "courseId": "c.id = :filter_course_id",
}

COURSE_ORDER_SQL = (
    "ORDER BY COALESCE(c.submitted_at, c.updated_at) DESC, c.updated_at DESC, c.id DESC"
)


@dataclass(frozen=True)
class CourseWriteResult:
    """``POST /management/courses`` 的结果：响应数据 + 幂等重放标记 + HTTP 状态。"""

    detail: CourseDetailData
    replayed: bool
    http_status: int


def lock_category_row(db: Session, category_id: str) -> Mapping[str, Any] | None:
    """以当前读锁定分类行，避免提交/审核沿用 REPEATABLE READ 旧快照。"""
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
            if attempt == 0 and is_record_changed(exc):
                continue
            raise
    return None


def run_mapped_write(db: Session, statement: str, params: dict[str, Any]) -> int:
    """执行一条参数化写语句，并把数据库 SIGNAL/CHECK 映射为统一业务错误。"""
    try:
        result = db.execute(text(statement), params)
    except DBAPIError as exc:
        mapped = translate_db_error(exc)
        if mapped is not None:
            raise mapped from exc
        raise
    rowcount = cast("CursorResult[Any]", result).rowcount
    return int(rowcount or 0)


def filtered_sql(select_statement: str, clauses: list[str], order: str) -> str:
    if not clauses:
        return f"{select_statement} {order}".strip()
    joined = " AND ".join(FILTER_CLAUSES[name] for name in clauses)
    return f"{select_statement} WHERE {joined} {order}".strip()


def count_sql(clauses: list[str]) -> str:
    base = (
        "SELECT COUNT(*) AS total_count FROM courses c"
        " JOIN users lecturer ON lecturer.id = c.lecturer_id"
        " JOIN course_categories category ON category.id = c.category_id"
    )
    return filtered_sql(base, clauses, "")


def lecturer_id_for_request(
    current: CurrentSession, access: CourseAccess, requested: str | None
) -> str:
    """规范化请求中的讲师归属，不读取或校验讲师当前状态。"""
    if not access.is_administrator:
        return current.user.id
    if requested is None:
        raise validation_error("lecturerId", "Administrator must assign a lecturer")
    return requested


def require_idempotency_key(value: str | None) -> str:
    key = value.strip() if isinstance(value, str) else ""
    if not 1 <= len(key) <= IDEMPOTENCY_KEY_MAX_LENGTH:
        raise AuthError(
            400,
            "INVALID_REQUEST",
            "Idempotency-Key header is required for this operation",
        )
    return key


def request_fingerprint(body: dict[str, Any]) -> str:
    canonical = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def validated_text(field: str, value: str, minimum: int, maximum: int) -> str:
    normalized = value.strip()
    if not minimum <= len(normalized) <= maximum:
        raise validation_error(
            field, f"{field} must be between {minimum} and {maximum} characters"
        )
    return normalized


def changed_fields(pairs: Mapping[str, tuple[Any, Any]]) -> list[str]:
    return [name for name, (before, after) in pairs.items() if before != after]


def version_conflict(facts: CourseFacts) -> AuthError:
    return AuthError(
        409,
        "VERSION_CONFLICT",
        "Course has been modified",
        data={"version": facts.version, "status": facts.status},
    )


def escape_like(value: str) -> str:
    escaped = value
    for character in ("!", "%", "_"):
        escaped = escaped.replace(character, f"!{character}")
    return escaped


def is_duplicate_key(exc: DBAPIError) -> bool:
    args = getattr(exc.orig, "args", ())
    if args and str(args[0]) in {"1062", "23000"}:
        return True
    return "Duplicate entry" in str(exc)


def is_deadlock(exc: DBAPIError) -> bool:
    args = getattr(exc.orig, "args", ())
    if args and str(args[0]) == "1213":
        return True
    return "Deadlock found" in str(exc)


def is_record_changed(exc: DBAPIError) -> bool:
    args = getattr(exc.orig, "args", ())
    if args and str(args[0]) == "1020":
        return True
    return "Record has changed since last read" in str(exc)


def mapped_or_original(exc: DBAPIError) -> BaseException:
    return translate_db_error(exc) or exc


def course_facts(row: Mapping[str, Any]) -> CourseFacts:
    return CourseFacts.from_row(row)


def category_ref(row: Mapping[str, Any]) -> CourseCategoryRef:
    return category_reference(
        str(row["category_id"]),
        str(row["category_name"]),
        row["category_enabled"],
    )


def as_int(value: object) -> int:
    return int(str(value))


def as_optional_int(value: object) -> int | None:
    return None if value is None else int(str(value))


def as_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    return str(value) in {"1", "True", "true"}


def as_text(value: object) -> str | None:
    return None if value is None else str(value)


def as_status(value: object) -> CourseStatus | None:
    return None if value is None else cast("CourseStatus", str(value))


def as_aware(value: object) -> datetime | None:
    if not isinstance(value, datetime):
        return None
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def as_aware_required(value: object) -> datetime:
    aware = as_aware(value)
    if aware is None:
        raise AuthError(500, "INTERNAL_ERROR", "Course row is missing a timestamp")
    return aware
