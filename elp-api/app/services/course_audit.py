"""课程审核状态机、幂等与不可变审计记录。"""

from __future__ import annotations

import json
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.security import utc_now
from app.models.course import Course
from app.schemas.course import CourseDetailData, CourseListData, CourseListQuery, CoursePreviewData
from app.schemas.course_audit import (
    CourseAuditDecisionRequest,
    CourseStatusRequest,
    SubmitCourseRequest,
)
from app.schemas.course_readiness import (
    CourseReadinessSnapshot,
    ReadinessChapter,
    ReadinessIssue,
    ReadinessVideo,
)
from app.services.course_access import (
    CourseAccess,
    load_visible_course,
    resolve_access,
    translate_db_error,
    validation_error,
)
from app.services.course_readiness import validate_course_readiness
from app.services.courses import CourseService, lock_category_row, run_mapped_write
from app.services.idempotency import (
    replay,
    request_fingerprint,
    require_idempotency_key,
    store,
)
from app.services.permissions import permissions_for_roles
from app.services.session import AuthError, CurrentSession


def list_course_audits(
    db: Session, current: CurrentSession, query: CourseListQuery
) -> CourseListData:
    _require_permission(current, "course:audit")
    if query.status == "DRAFT":
        raise validation_error("status", "Draft courses are not part of course audits")
    effective = query.model_copy(update={"status": query.status or "PENDING_REVIEW"})
    access = CourseAccess(
        user_id=current.user.id,
        scope="all",
        permissions=frozenset(permissions_for_roles(role.code for role in current.user.roles)),
    )
    return CourseService(db).list_courses(access, effective)


def get_course_audit_detail(
    db: Session, current: CurrentSession, course_id: str
) -> CoursePreviewData:
    _require_permission(current, "course:audit")
    access = CourseAccess(
        user_id=current.user.id,
        scope="all",
        permissions=frozenset(permissions_for_roles(role.code for role in current.user.roles)),
    )
    return CourseService(db).preview(access, course_id)


def submit_course(
    db: Session,
    current: CurrentSession,
    course_id: str,
    payload: SubmitCourseRequest,
    idempotency_key: str | None,
    request_id: str,
) -> CourseDetailData:
    access = resolve_access(current)
    key = require_idempotency_key(idempotency_key)
    path = f"/management/courses/{course_id}/submit"
    fingerprint = request_fingerprint(payload.model_dump(mode="json"))
    course = load_visible_course(db, course_id, access, for_update=True)
    snapshot = replay(db, user_id=current.user.id, path=path, key=key, fingerprint=fingerprint)
    if snapshot is not None:
        return CourseDetailData.model_validate(snapshot)
    _require_version(course, payload.version)
    allowed = {"DRAFT", "REJECTED", "OFFLINE"} if access.is_administrator else {"DRAFT", "REJECTED"}
    if course.status not in allowed:
        raise _invalid_transition(course)
    _require_ready(db, course)

    before = course.status
    now = utc_now()
    course.status = "PENDING_REVIEW"
    course.submitted_at = now
    course.reviewed_at = None
    course.rejection_reason = None
    course.updated_at = now
    try:
        db.flush()
        _append_audit(db, course, current.user.id, "SUBMIT", before, None, request_id)
        _write_log(db, course, current.user.id, "COURSE_SUBMIT", request_id)
        detail = CourseService(db).detail(access, course_id)
        store(
            db,
            user_id=current.user.id,
            path=path,
            key=key,
            fingerprint=fingerprint,
            response_snapshot=detail.model_dump(mode="json"),
        )
        db.commit()
    except DBAPIError as exc:
        db.rollback()
        mapped = translate_db_error(exc)
        raise (mapped or exc) from exc
    return detail


def decide_course_audit(
    db: Session,
    current: CurrentSession,
    course_id: str,
    payload: CourseAuditDecisionRequest,
    idempotency_key: str | None,
    request_id: str,
) -> CourseDetailData:
    _require_permission(current, "course:audit")
    granted = frozenset(permissions_for_roles(role.code for role in current.user.roles))
    access = CourseAccess(user_id=current.user.id, scope="all", permissions=granted)
    key = require_idempotency_key(idempotency_key)
    path = f"/admin/courses/{course_id}/audit/decision"
    fingerprint = request_fingerprint(payload.model_dump(mode="json"))
    course = load_visible_course(db, course_id, access, for_update=True)
    snapshot = replay(db, user_id=current.user.id, path=path, key=key, fingerprint=fingerprint)
    if snapshot is not None:
        return CourseDetailData.model_validate(snapshot)
    _require_version(course, payload.version)
    if course.status != "PENDING_REVIEW":
        raise _invalid_transition(course)
    reason = payload.reason.strip()
    if payload.action == "REJECT" and not reason:
        raise validation_error("reason", "Rejection reason is required")
    if payload.action == "APPROVE":
        _require_ready(db, course)

    before = course.status
    now = utc_now()
    course.reviewed_at = now
    if payload.action == "APPROVE":
        course.status = "PUBLISHED"
        course.approved_version = int(course.version)
        course.published_at = now
        course.rejection_reason = None
        audit_action = "APPROVE"
    else:
        course.status = "REJECTED"
        course.rejection_reason = reason
        audit_action = "REJECT"
    course.updated_at = now
    try:
        db.flush()
        _append_audit(db, course, current.user.id, audit_action, before, reason or None, request_id)
        _write_log(db, course, current.user.id, f"COURSE_{audit_action}", request_id)
        detail = CourseService(db).detail(access, course_id)
        store(
            db,
            user_id=current.user.id,
            path=path,
            key=key,
            fingerprint=fingerprint,
            response_snapshot=detail.model_dump(mode="json"),
        )
        db.commit()
    except DBAPIError as exc:
        db.rollback()
        mapped = translate_db_error(exc)
        raise (mapped or exc) from exc
    return detail


def change_course_status(
    db: Session,
    current: CurrentSession,
    course_id: str,
    payload: CourseStatusRequest,
    idempotency_key: str | None,
    request_id: str,
) -> CourseDetailData:
    _require_permission(current, "course:manage:all")
    access = resolve_access(current)
    key = require_idempotency_key(idempotency_key)
    path = f"/admin/courses/{course_id}/status"
    fingerprint = request_fingerprint(payload.model_dump(mode="json"))
    course = load_visible_course(db, course_id, access, for_update=True)
    snapshot = replay(db, user_id=current.user.id, path=path, key=key, fingerprint=fingerprint)
    if snapshot is not None:
        return CourseDetailData.model_validate(snapshot)
    _require_version(course, payload.version)
    expected = "PUBLISHED" if payload.action == "OFFLINE" else "OFFLINE"
    if course.status != expected:
        raise _invalid_transition(course)
    if payload.action == "REPUBLISH":
        if course.approved_version != int(course.version):
            raise _invalid_transition(course)
        # 下架期间分类可能被停用、视频可能被置为非 READY，直接上架会绕过 §4.2 就绪口径。
        _require_ready(db, course)

    before = course.status
    now = utc_now()
    reason = payload.reason.strip() or None
    if payload.action == "OFFLINE":
        course.status = "OFFLINE"
        audit_action = "OFFLINE"
    else:
        course.status = "PUBLISHED"
        course.published_at = now
        audit_action = "REPUBLISH"
    course.updated_at = now
    try:
        db.flush()
        _append_audit(db, course, current.user.id, audit_action, before, reason, request_id)
        _write_log(db, course, current.user.id, f"COURSE_{audit_action}", request_id)
        detail = CourseService(db).detail(access, course_id)
        store(
            db,
            user_id=current.user.id,
            path=path,
            key=key,
            fingerprint=fingerprint,
            response_snapshot=detail.model_dump(mode="json"),
        )
        db.commit()
    except DBAPIError as exc:
        db.rollback()
        mapped = translate_db_error(exc)
        raise (mapped or exc) from exc
    return detail


def _require_permission(current: CurrentSession, permission: str) -> None:
    granted = frozenset(permissions_for_roles(role.code for role in current.user.roles))
    if permission not in granted:
        raise AuthError(403, "FORBIDDEN", f"Missing required permission: {permission}")


def _require_version(course: Course, version: int) -> None:
    if version != int(course.version):
        raise AuthError(
            409,
            "VERSION_CONFLICT",
            "Course has been modified",
            data={"version": int(course.version), "status": course.status},
        )


def _invalid_transition(course: Course) -> AuthError:
    return AuthError(
        409,
        "INVALID_STATE_TRANSITION",
        "Course state does not allow this operation",
        data={"version": int(course.version), "status": course.status},
    )


def _require_ready(db: Session, course: Course) -> None:
    # 与分类启停使用同一行锁顺序（课程 -> 分类）。LOCK IN SHARE MODE 是当前读，
    # 既能看到管理员已提交的停用，又持有共享锁阻止分类在提交/审核完成前被停用。
    category = lock_category_row(db, course.category_id)
    chapter_rows = (
        db.execute(
            text(
                "SELECT ch.id, ch.title, ch.enabled, v.id AS video_id, v.title AS video_title,"
                " v.enabled AS video_enabled, v.status AS video_status, v.duration_sec,"
                " v.width, v.height FROM course_chapters ch LEFT JOIN videos v"
                " ON v.chapter_id = ch.id WHERE ch.course_id = :course_id"
                " ORDER BY ch.sort_order, ch.id, v.sort_order, v.id"
            ),
            {"course_id": course.id},
        )
        .mappings()
        .all()
    )
    chapters: dict[str, ReadinessChapter] = {}
    videos: dict[str, list[ReadinessVideo]] = {}
    for row in chapter_rows:
        chapter_id = str(row["id"])
        if chapter_id not in chapters:
            chapters[chapter_id] = ReadinessChapter(
                id=chapter_id, title=str(row["title"]), enabled=bool(row["enabled"]), videos=()
            )
            videos[chapter_id] = []
        if row["video_id"] is not None:
            videos[chapter_id].append(
                ReadinessVideo(
                    id=str(row["video_id"]),
                    chapterId=chapter_id,
                    title=str(row["video_title"]),
                    enabled=bool(row["video_enabled"]),
                    status=str(row["video_status"]),
                    durationSec=_optional_int(row["duration_sec"]),
                    width=_optional_int(row["width"]),
                    height=_optional_int(row["height"]),
                )
            )
    snapshot = CourseReadinessSnapshot(
        id=course.id,
        title=course.title,
        categoryId=course.category_id,
        summary=course.summary,
        sensitivity=course.sensitivity,
        coverStatus=course.cover_status,
        chapters=tuple(
            ReadinessChapter(
                id=chapter.id,
                title=chapter.title,
                enabled=chapter.enabled,
                videos=tuple(videos[chapter.id]),
            )
            for chapter in chapters.values()
        ),
    )
    result = validate_course_readiness(snapshot)
    issues = list(result.issues)
    if category is None:
        issues.append(
            ReadinessIssue(
                code="COURSE_CATEGORY_REQUIRED",
                message="Course category does not exist",
                field="categoryId",
            )
        )
    elif not bool(category["enabled"]):
        issues.append(
            ReadinessIssue(
                code="COURSE_CATEGORY_DISABLED",
                message="Course category is disabled",
                field="categoryId",
            )
        )
    if not result.ready or issues:
        raise AuthError(
            422,
            "COURSE_NOT_READY",
            "Course does not satisfy review requirements",
            errors=tuple(
                (_issue_field(issue.field, issue.chapterId, issue.videoId), issue.message)
                for issue in issues
            ),
            data={"issues": [issue.model_dump(mode="json") for issue in issues]},
        )


def _issue_field(field: str | None, chapter_id: str | None, video_id: str | None) -> str:
    if video_id is not None:
        return f"chapters.{chapter_id}.videos.{video_id}"
    if chapter_id is not None:
        return f"chapters.{chapter_id}"
    return field or "course"


def _optional_int(value: object) -> int | None:
    return None if value is None else int(str(value))


def _append_audit(
    db: Session,
    course: Course,
    operator_id: str,
    action: str,
    from_status: str,
    reason: str | None,
    request_id: str,
) -> None:
    run_mapped_write(
        db,
        """
        INSERT INTO course_audit_records
               (id, course_id, operator_id, action, from_status, to_status, reason,
                course_version, request_id, created_at)
        VALUES (:id, :course_id, :operator_id, :action, :from_status, :to_status, :reason,
                :course_version, :request_id, :created_at)
        """,
        {
            "id": str(uuid4()),
            "course_id": course.id,
            "operator_id": operator_id,
            "action": action,
            "from_status": from_status,
            "to_status": course.status,
            "reason": reason,
            "course_version": int(course.version),
            "request_id": request_id[:64],
            "created_at": utc_now(),
        },
    )


def _write_log(db: Session, course: Course, operator_id: str, action: str, request_id: str) -> None:
    run_mapped_write(
        db,
        """
        INSERT INTO operation_logs
               (id, operator_id, action, target_type, target_id, detail_json, request_id,
                created_at)
        VALUES (:id, :operator_id, :action, 'course', :course_id, :detail, :request_id,
                :created_at)
        """,
        {
            "id": str(uuid4()),
            "operator_id": operator_id,
            "action": action,
            "course_id": course.id,
            "detail": _json_detail(course),
            "request_id": request_id[:64],
            "created_at": utc_now(),
        },
    )


def _json_detail(course: Course) -> str:
    return json.dumps(
        {"status": course.status, "version": int(course.version)},
        separators=(",", ":"),
    )
