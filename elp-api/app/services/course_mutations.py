"""课程创建与基本信息更新服务（含幂等重放、乐观锁与不可变审计留痕）。"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.security import utc_now
from app.models.course import (
    SUMMARY_MAX_LENGTH,
    SUMMARY_MIN_LENGTH,
    TITLE_MAX_LENGTH,
    TITLE_MIN_LENGTH,
    Course,
)
from app.schemas.course import (
    CourseDetailData,
    CreateCourseRequest,
    UpdateCourseRequest,
)
from app.services.course_access import (
    CourseAccess,
    CourseFacts,
    assert_editable,
    load_visible_course,
    validation_error,
)
from app.services.course_helpers import (
    COURSE_CREATE_DEADLOCK_ATTEMPTS,
    IDEMPOTENCY_PATH,
    IDEMPOTENCY_RETENTION,
    CourseWriteResult,
    as_bool,
    changed_fields,
    is_deadlock,
    is_duplicate_key,
    lecturer_id_for_request,
    lock_category_row,
    mapped_or_original,
    request_fingerprint,
    require_idempotency_key,
    run_mapped_write,
    validated_text,
    version_conflict,
)
from app.services.course_queries import CourseQueryBase
from app.services.media_cleanup import schedule_refresh_jobs
from app.services.session import AuthError, CurrentSession


class CourseMutationBase(CourseQueryBase):
    """课程创建、修改、幂等与操作/审核留痕。"""

    def create(
        self,
        current: CurrentSession,
        access: CourseAccess,
        payload: CreateCourseRequest,
        idempotency_key: str | None,
        request_id: str,
    ) -> CourseWriteResult:
        """创建 ``DRAFT`` 课程草稿，并按用户+路径+幂等键实现幂等。"""
        key = require_idempotency_key(idempotency_key)
        title = validated_text("title", payload.title, TITLE_MIN_LENGTH, TITLE_MAX_LENGTH)
        summary = validated_text(
            "summary", payload.summary, SUMMARY_MIN_LENGTH, SUMMARY_MAX_LENGTH
        )
        lecturer_id = lecturer_id_for_request(current, access, payload.lecturerId)
        fingerprint = request_fingerprint(
            {
                "title": title,
                "categoryId": payload.categoryId,
                "summary": summary,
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
                self.db.commit()
            except DBAPIError as exc:
                self.db.rollback()
                if is_deadlock(exc):
                    try:
                        recovered = self._replay_or_conflict(user_id, key, fingerprint)
                    except DBAPIError as replay_exc:
                        if attempt + 1 < COURSE_CREATE_DEADLOCK_ATTEMPTS:
                            continue
                        raise mapped_or_original(replay_exc) from replay_exc
                    if recovered is not None:
                        return recovered
                    if attempt + 1 < COURSE_CREATE_DEADLOCK_ATTEMPTS:
                        continue
                recovered = self._recover_concurrent_claim(exc, user_id, key, fingerprint)
                if recovered is not None:
                    return recovered
                raise mapped_or_original(exc) from exc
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
        """修改课程基本信息：状态权限、乐观锁、封面刷新调度与触发器错误映射。"""
        course = load_visible_course(self.db, course_id, access, for_update=True)
        facts = CourseFacts.from_course(course)
        assert_editable(access, facts)
        if payload.version != facts.version:
            raise version_conflict(facts)

        next_title = (
            validated_text("title", payload.title, TITLE_MIN_LENGTH, TITLE_MAX_LENGTH)
            if payload.title is not None
            else course.title
        )
        next_summary = (
            validated_text("summary", payload.summary, SUMMARY_MIN_LENGTH, SUMMARY_MAX_LENGTH)
            if payload.summary is not None
            else course.summary
        )
        next_category_id = course.category_id
        if payload.categoryId is not None and payload.categoryId != course.category_id:
            self._require_usable_category(payload.categoryId, keeping=course.category_id)
            next_category_id = payload.categoryId
        next_lecturer_id = course.lecturer_id
        if (
            access.is_administrator
            and payload.lecturerId is not None
            and payload.lecturerId != course.lecturer_id
        ):
            next_lecturer_id = self._resolve_lecturer(current, access, payload.lecturerId)

        changed = changed_fields(
            {
                "title": (course.title, next_title),
                "summary": (course.summary, next_summary),
                "categoryId": (course.category_id, next_category_id),
                "lecturerId": (course.lecturer_id, next_lecturer_id),
            }
        )
        if not changed:
            self.db.commit()
            return self._detail(course.id, access)

        course.title = next_title
        course.summary = next_summary
        course.category_id = next_category_id
        course.lecturer_id = next_lecturer_id
        course.version = facts.version + 1
        course.updated_at = utc_now()
        audit_required = access.is_administrator and facts.status == "OFFLINE"

        try:
            self.db.flush()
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
                    "auditRecordWritten": audit_required,
                },
                request_id=request_id,
            )
            self.db.commit()
        except DBAPIError as exc:
            self.db.rollback()
            raise mapped_or_original(exc) from exc
        return self._detail(course.id, access)

    def _require_usable_category(self, category_id: str, *, keeping: str | None) -> None:
        row = lock_category_row(self.db, category_id)
        if row is None:
            raise validation_error("categoryId", "Category does not exist")
        if not as_bool(row["enabled"]) and category_id != keeping:
            raise validation_error("categoryId", "Category is disabled and cannot be selected")

    def _resolve_lecturer(
        self, current: CurrentSession, access: CourseAccess, requested: str | None
    ) -> str:
        lecturer_id = lecturer_id_for_request(current, access, requested)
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
        if not as_bool(row["is_lecturer"]):
            raise validation_error("lecturerId", "Target user is not a lecturer")

    def _replay_or_conflict(
        self, user_id: str, key: str, fingerprint: str
    ) -> CourseWriteResult | None:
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
        if not is_duplicate_key(exc):
            return None
        self.db.rollback()
        try:
            return self._replay_or_conflict(user_id, key, fingerprint)
        except AuthError:
            raise
        except DBAPIError as retry_exc:
            raise mapped_or_original(retry_exc) from retry_exc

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
