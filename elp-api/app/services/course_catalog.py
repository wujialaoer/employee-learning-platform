"""学员课程中心查询：已发布过滤、个人学习状态和无百分比响应。"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, cast

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core import security
from app.core.config import get_settings
from app.schemas.course_catalog import (
    CategorySummary,
    CourseCatalogItem,
    CourseCoverData,
    CourseListData,
    CourseListQuery,
    LearnerCapabilities,
    LearningAction,
    LearningAssistData,
    LearningAssistStatus,
    LearningStatus,
    LearningSummary,
)
from app.services.cover_tokens import signed_cover_url
from app.services.permissions import permissions_for_roles
from app.services.session import AuthError, CurrentSession

_ALLOWED_ASSIST: tuple[LearningAssistStatus, ...] = (
    "PENDING",
    "PROCESSING",
    "READY",
    "EMPTY",
    "FAILED",
)

_CATALOG_SELECT = """
SELECT vc.course_id, vc.title, vc.summary, vc.lecturer_id, vc.lecturer_name,
       vc.category_id, vc.category_name, vc.cover_status, vc.cover_object_key,
       vc.published_at, vc.valid_video_count, vc.total_duration_sec,
       vc.learner_count, vc.rating_count, vc.average_rating, c.sensitivity,
       c.version AS course_version, c.source_video_id,
       (SELECT clr.status FROM course_learning_records clr
         WHERE clr.user_id = :user_id AND clr.course_id = vc.course_id) AS learning_status,
       (SELECT COUNT(*) FROM video_progress vp
          JOIN course_chapters ch ON ch.course_id = vc.course_id
          JOIN videos v ON v.chapter_id = ch.id
         WHERE vp.user_id = :user_id AND vp.course_id = vc.course_id
           AND vp.video_id = v.id AND ch.enabled = 1 AND v.enabled = 1
           AND v.status = 'READY' AND vp.status = 'COMPLETED') AS completed_count,
       (SELECT MAX(clr.last_learned_at) FROM course_learning_records clr
         WHERE clr.user_id = :user_id AND clr.course_id = vc.course_id) AS last_learned_at,
       (SELECT v.id FROM course_chapters ch
          JOIN videos v ON v.chapter_id = ch.id
          LEFT JOIN video_progress vp ON vp.user_id = :user_id
           AND vp.course_id = vc.course_id AND vp.video_id = v.id
         WHERE ch.course_id = vc.course_id AND ch.enabled = 1 AND v.enabled = 1
           AND v.status = 'READY' AND (vp.id IS NULL OR vp.status <> 'COMPLETED')
         ORDER BY ch.sort_order, v.sort_order, v.id LIMIT 1) AS next_video_id,
       (SELECT lac.status FROM learning_assist_contents lac
         WHERE lac.course_id = vc.course_id) AS assist_status,
       (SELECT q.enabled FROM quizzes q WHERE q.course_id = vc.course_id) AS quiz_enabled
  FROM v_course_catalog vc
  JOIN courses c ON c.id = vc.course_id
 WHERE c.status = 'PUBLISHED'
"""

_ORDER_BY: dict[str, str] = {
    "latest": "vc.published_at DESC, vc.course_id DESC",
    "recentlyLearned": (
        "last_learned_at IS NULL, last_learned_at DESC, vc.published_at DESC, vc.course_id DESC"
    ),
    "rating": (
        "vc.average_rating IS NULL, vc.average_rating DESC, vc.rating_count DESC,"
        " vc.published_at DESC"
    ),
}


def require_learn_permission(current: CurrentSession) -> None:
    permissions = permissions_for_roles(role.code for role in current.user.roles)
    if "course:learn" not in permissions:
        raise AuthError(403, "FORBIDDEN", "Course learning permission is required")


def assist_data(sensitivity: str, stored: object) -> LearningAssistData:
    if sensitivity == "SENSITIVE":
        return LearningAssistData(status="DISABLED")
    status = str(stored) if stored is not None else "PENDING"
    return LearningAssistData(status=status if status in _ALLOWED_ASSIST else "PENDING")


def cover_data(
    status: str,
    *,
    course_id: str,
    object_key: str | None,
    source_video_id: str | None,
    course_version: int,
) -> CourseCoverData:
    return CourseCoverData(
        status=status,
        url=signed_cover_url(
            status=status,
            course_id=course_id,
            object_key=object_key,
            source_video_id=source_video_id,
            course_version=course_version,
            secret=security.auth_key(get_settings().auth_signing_secret),
        ),
    )


def iso_utc(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def learning_summary(row: Any) -> LearningSummary:
    stored = row.get("learning_status")
    status: LearningStatus = "NOT_STARTED" if stored is None else cast(LearningStatus, str(stored))
    action: LearningAction = (
        "START" if status == "NOT_STARTED" else "REVIEW" if status == "COMPLETED" else "CONTINUE"
    )
    return LearningSummary(
        status=status,
        completedVideoCount=int(row.get("completed_count") or 0),
        totalVideoCount=int(row.get("valid_video_count") or 0),
        lastLearnedAt=iso_utc(row.get("last_learned_at")),
        nextVideoId=None if status == "COMPLETED" else _optional_text(row.get("next_video_id")),
        action=action,
    )


def _optional_text(value: object) -> str | None:
    return None if value is None else str(value)


def _escape_like(value: str) -> str:
    return value.replace("!", "!!").replace("%", "!%").replace("_", "!_")


def _filters(query: CourseListQuery) -> tuple[list[str], dict[str, object]]:
    clauses: list[str] = []
    params: dict[str, object] = {}
    if query.keyword:
        clauses.append("(vc.title LIKE :keyword ESCAPE '!' OR vc.summary LIKE :keyword ESCAPE '!')")
        params["keyword"] = f"%{_escape_like(query.keyword)}%"
    if query.categoryId:
        clauses.append("vc.category_id = :category_id")
        params["category_id"] = query.categoryId
    return clauses, params


def _catalog_item(
    row: Any,
    can_interact: bool,
    can_take_quiz: bool,
) -> CourseCatalogItem:
    quiz_enabled = bool(row["quiz_enabled"])
    return CourseCatalogItem(
        id=str(row["course_id"]),
        title=str(row["title"]),
        sensitivity=str(row["sensitivity"]),
        summary=str(row["summary"]),
        category=CategorySummary(id=str(row["category_id"]), name=str(row["category_name"])),
        lecturer={"id": str(row["lecturer_id"]), "displayName": str(row["lecturer_name"])},
        cover=cover_data(
            str(row["cover_status"]),
            course_id=str(row["course_id"]),
            object_key=None if row["cover_object_key"] is None else str(row["cover_object_key"]),
            source_video_id=(
                None if row["source_video_id"] is None else str(row["source_video_id"])
            ),
            course_version=int(row["course_version"]),
        ),
        videoCount=int(row["valid_video_count"]),
        totalDurationSec=int(row["total_duration_sec"] or 0),
        learnerCount=int(row["learner_count"] or 0),
        averageRating=None if row["average_rating"] is None else float(row["average_rating"]),
        ratingCount=int(row["rating_count"] or 0),
        quizEnabled=quiz_enabled,
        learning=learning_summary(row),
        learningAssist=assist_data(str(row["sensitivity"]), row["assist_status"]),
        capabilities=LearnerCapabilities(
            canLearn=True,
            canViewDetail=True,
            canRate=can_interact,
            canComment=can_interact,
            canTakeQuiz=quiz_enabled and can_take_quiz,
        ),
    )


def list_course_catalog(
    db: Session, current: CurrentSession, query: CourseListQuery
) -> CourseListData:
    require_learn_permission(current)
    clauses, params = _filters(query)
    params["user_id"] = current.user.id
    where = " AND " + " AND ".join(clauses) if clauses else ""
    total = int(
        db.execute(
            text(
                "SELECT COUNT(*) FROM v_course_catalog vc"
                " JOIN courses c ON c.id = vc.course_id"
                f" WHERE c.status = 'PUBLISHED'{where}"
            ),
            params,
        ).scalar_one()
    )
    statement = (
        f"{_CATALOG_SELECT}{where} ORDER BY {_ORDER_BY[query.sort]} LIMIT :limit OFFSET :offset"
    )
    params["limit"] = query.pageSize
    params["offset"] = (query.page - 1) * query.pageSize
    rows = db.execute(text(statement), params).mappings().all()
    permissions = permissions_for_roles(role.code for role in current.user.roles)
    return CourseListData(
        items=[
            _catalog_item(
                row,
                can_interact="review:create" in permissions,
                can_take_quiz="quiz:take" in permissions,
            )
            for row in rows
        ],
        total=total,
        page=query.page,
        pageSize=query.pageSize,
        totalPages=(total + query.pageSize - 1) // query.pageSize if total else 0,
    )
