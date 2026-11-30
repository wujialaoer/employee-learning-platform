"""单学员跨课程统计明细查询。"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal, cast

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.schemas.learner_statistics import (
    LearnerCourseRecord,
    LearnerDetailData,
    LearnerDetailQuery,
)
from app.schemas.statistics import LecturerRef, StatisticsQuery
from app.services.session import AuthError, CurrentSession
from app.services.statistics.common import resolve_scope, scoped_courses, window


def get_learner_statistics(
    db: Session,
    current: CurrentSession,
    user_id: str,
    query: LearnerDetailQuery,
) -> LearnerDetailData:
    scope = resolve_scope(current)
    learner = (
        db.execute(
            text("SELECT id, username, display_name FROM users WHERE id=:user_id"),
            {"user_id": user_id},
        )
        .mappings()
        .first()
    )
    if learner is None:
        raise AuthError(404, "NOT_FOUND", "Learner not found")

    role_cte, role_params = scoped_courses(scope, StatisticsQuery())
    scope_query = StatisticsQuery(course_id=query.course_id, category_id=query.category_id)
    cte, params = scoped_courses(scope, scope_query)
    params["user_id"] = user_id
    if query.course_id:
        visible_course = db.scalar(
            text(cte + " SELECT id FROM scoped_courses WHERE id=:requested_course_id LIMIT 1"),
            {**params, "requested_course_id": query.course_id},
        )
        if visible_course is None:
            raise AuthError(404, "COURSE_NOT_FOUND", "Course not found")
    if scope.mode == "OWN_COURSES":
        common_course = db.scalar(
            text(
                role_cte + " SELECT clr.id FROM course_learning_records clr"
                " JOIN scoped_courses s ON s.id=clr.course_id"
                " WHERE clr.user_id=:user_id LIMIT 1"
            ),
            {**role_params, "user_id": user_id},
        )
        if common_course is None:
            raise AuthError(404, "NOT_FOUND", "Learner has no visible course records")
    clauses = ["clr.user_id=:user_id"]
    if query.course_id:
        clauses.append("clr.course_id=:course_id")
        params["course_id"] = query.course_id
    if query.category_id:
        clauses.append("c.category_id=:category_id")
        params["category_id"] = query.category_id
    if query.status:
        clauses.append("clr.status=:status")
        params["status"] = query.status
    if query.date_from is not None and query.date_to is not None:
        dates = window(query.date_from, query.date_to)
        clauses.append("clr.started_at >= :from AND clr.started_at < :to")
        params.update({"from": dates.utc_from, "to": dates.utc_to})
    where = " AND ".join(clauses)
    total = int(
        db.execute(
            text(
                cte + f" SELECT COUNT(*) FROM course_learning_records clr"
                f" JOIN scoped_courses s ON s.id=clr.course_id"
                f" JOIN courses c ON c.id=s.id WHERE {where}"
            ),
            params,
        ).scalar_one()
    )
    page_size = query.page_size
    params.update({"limit": page_size, "offset": (query.page - 1) * page_size})
    rows = (
        db.execute(
            text(
                cte
                + f"""
            SELECT s.id, s.title, s.lecturer_id, s.lecturer_name, clr.status,
                   clr.last_learned_at, clr.started_at, clr.completed_at,
                   COUNT(CASE WHEN vp.status='COMPLETED' THEN 1 END) AS completed_count,
                   COUNT(v.id) AS total_count
            FROM course_learning_records clr
            JOIN scoped_courses s ON s.id=clr.course_id
            JOIN courses c ON c.id=s.id
            LEFT JOIN course_chapters ch ON ch.course_id=s.id AND ch.enabled=1
            LEFT JOIN videos v ON v.chapter_id=ch.id AND v.enabled=1 AND v.status='READY'
            LEFT JOIN video_progress vp ON vp.user_id=clr.user_id
             AND vp.course_id=clr.course_id AND vp.video_id=v.id
            WHERE {where}
            GROUP BY clr.id, s.id, s.title, s.lecturer_id, s.lecturer_name, clr.status,
                     clr.last_learned_at, clr.started_at, clr.completed_at
            ORDER BY clr.last_learned_at IS NULL, clr.last_learned_at DESC, s.id ASC
            LIMIT :limit OFFSET :offset
            """
            ),
            params,
        )
        .mappings()
        .all()
    )
    return LearnerDetailData(
        learner={
            "id": str(learner["id"]),
            "username": str(learner["username"]),
            "displayName": str(learner["display_name"]),
        },
        scope=cast("Literal['OWN_COURSES', 'ALL_COURSES']", scope.mode),
        items=[_record(row) for row in rows],
        total=total,
        page=query.page,
        pageSize=page_size,
        totalPages=(total + page_size - 1) // page_size,
    )


def _record(row: Any) -> LearnerCourseRecord:
    return LearnerCourseRecord(
        courseId=str(row["id"]),
        courseTitle=str(row["title"]),
        lecturer=LecturerRef(id=str(row["lecturer_id"]), displayName=str(row["lecturer_name"])),
        status=str(row["status"]),
        completedVideoCount=int(row["completed_count"]),
        totalVideoCount=int(row["total_count"]),
        lastLearnedAt=_utc(row["last_learned_at"]),
        startedAt=_utc(row["started_at"]),
        completedAt=_utc(row["completed_at"]),
    )


def _utc(value: object) -> datetime | None:
    if not isinstance(value, datetime):
        return None
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
