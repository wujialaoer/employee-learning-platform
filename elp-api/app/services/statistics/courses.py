"""课程统计列表、单课程统计与学员明细。"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.schemas.course_statistics import (
    CourseIdentity,
    CourseStatisticsDetailData,
    CourseStatisticsListData,
    CourseStatisticsQuery,
    LearnerStatisticsItem,
    LearnerStatisticsListData,
    LearnerStatisticsQuery,
)
from app.schemas.statistics import (
    CourseRanking,
    LearningStatusDistribution,
    LecturerRef,
    StatisticsQuery,
    TrendQuery,
)
from app.services.session import AuthError, CurrentSession
from app.services.statistics.common import query_window, resolve_scope, scoped_courses
from app.services.statistics.dashboards import (
    _rating,
    statistics_overview,
    statistics_trends,
)

_SORT_COLUMNS = {
    "learnerCount": "learner_count",
    "completedLearnerCount": "completed_count",
    "completedVideoCount": "completed_video_count",
    "averageRating": "average_rating",
}


def list_course_statistics(
    db: Session, current: CurrentSession, query: CourseStatisticsQuery
) -> CourseStatisticsListData:
    scope = resolve_scope(current)
    dates = query_window(query)
    cte, params = _scoped_courses(scope, query)
    params.update({"from": dates.utc_from, "to": dates.utc_to})
    total = int(
        db.execute(text(cte + " SELECT COUNT(*) AS total FROM scoped_courses"), params).scalar_one()
    )
    page_size = query.page_size
    offset = (query.page - 1) * page_size
    params.update({"limit": page_size, "offset": offset})
    order = _SORT_COLUMNS[query.sort]
    rows = (
        db.execute(
            text(
                cte
                + f"""
            SELECT s.id, s.title, s.lecturer_id, s.lecturer_name,
             COALESCE(l.learner_count,0) AS learner_count,
             COALESCE(p.in_progress_count,0) AS in_progress_count,
             COALESCE(c.completed_count,0) AS completed_count,
             COALESCE(v.completed_video_count,0) AS completed_video_count,
             COALESCE(r.rating_count,0) AS rating_count, r.average_rating
            FROM scoped_courses s
            LEFT JOIN (
             SELECT course_id, COUNT(DISTINCT user_id) AS learner_count
             FROM learning_sessions WHERE started_at >= :from AND started_at < :to
             GROUP BY course_id
            ) l ON l.course_id=s.id
            LEFT JOIN (
             SELECT course_id, COUNT(DISTINCT user_id) AS in_progress_count
             FROM course_learning_records
             WHERE started_at < :to
               AND (completed_at IS NULL OR completed_at >= :to)
             GROUP BY course_id
            ) p ON p.course_id=s.id
            LEFT JOIN (
             SELECT course_id, COUNT(DISTINCT user_id) AS completed_count
             FROM course_learning_records
             WHERE completed_at >= :from AND completed_at < :to
             GROUP BY course_id
            ) c ON c.course_id=s.id
            LEFT JOIN (
             SELECT vp.course_id, COUNT(DISTINCT vp.user_id, vp.video_id)
               AS completed_video_count
             FROM video_progress vp JOIN videos v ON v.id=vp.video_id
             JOIN course_chapters ch ON ch.id=v.chapter_id
             WHERE ch.enabled=1 AND v.enabled=1 AND v.status='READY'
               AND vp.completed_at >= :from AND vp.completed_at < :to
             GROUP BY vp.course_id
            ) v ON v.course_id=s.id
            LEFT JOIN (
             SELECT r.course_id, COUNT(*) AS rating_count, AVG(r.rating) AS average_rating
             FROM course_ratings r
             WHERE r.created_at >= :from AND r.created_at < :to
               AND NOT EXISTS (SELECT 1 FROM course_comments c WHERE c.course_id=r.course_id AND c.user_id=r.user_id AND c.parent_id IS NULL AND c.moderation_status='HIDDEN')
             GROUP BY r.course_id
            ) r ON r.course_id=s.id
            ORDER BY {order} DESC, s.id ASC LIMIT :limit OFFSET :offset
            """
            ),
            params,
        )
        .mappings()
        .all()
    )
    return CourseStatisticsListData(
        items=[_ranking(row) for row in rows],
        total=total,
        page=query.page,
        pageSize=page_size,
        totalPages=(total + page_size - 1) // page_size if total else 0,
    )


def get_course_statistics(
    db: Session, current: CurrentSession, course_id: str, query: StatisticsQuery
) -> CourseStatisticsDetailData:
    scope = resolve_scope(current)
    course = _course_identity(db, scope, course_id)
    effective = query.model_copy(update={"course_id": course_id})
    overview = statistics_overview(db, current, effective)
    trends = statistics_trends(
        db,
        current,
        TrendQuery(
            date_from=effective.date_from,
            date_to=effective.date_to,
            course_id=course_id,
            interval="day",
        ),
    )
    dates = query_window(effective)
    cte, params = scoped_courses(scope, effective)
    params["to"] = dates.utc_to
    video_row = (
        db.execute(
            text(
                cte
                + """
            SELECT
             COALESCE(SUM(CASE WHEN vp.id IS NULL OR vp.last_watched_at >= :to
                 THEN 1 ELSE 0 END),0) AS not_started,
             COALESCE(SUM(CASE WHEN vp.id IS NOT NULL AND vp.last_watched_at < :to
                 AND (vp.completed_at IS NULL OR vp.completed_at >= :to) THEN 1 ELSE 0 END),0)
               AS in_progress,
             COALESCE(SUM(CASE WHEN vp.completed_at IS NOT NULL AND vp.completed_at < :to
                 THEN 1 ELSE 0 END),0) AS completed
            FROM course_learning_records clr
            JOIN scoped_courses s ON s.id=clr.course_id
            JOIN course_chapters ch ON ch.course_id=s.id AND ch.enabled=1
            JOIN videos v ON v.chapter_id=ch.id AND v.enabled=1 AND v.status='READY'
            LEFT JOIN video_progress vp ON vp.user_id=clr.user_id
             AND vp.course_id=clr.course_id AND vp.video_id=v.id
            WHERE clr.started_at < :to
            """
            ),
            params,
        )
        .mappings()
        .one()
    )
    learner_row = (
        db.execute(
            text(
                "SELECT"
                " COALESCE(SUM(CASE WHEN started_at IS NULL OR started_at >= :to"
                "   THEN 1 ELSE 0 END),0) AS not_started,"
                " COALESCE(SUM(CASE WHEN started_at < :to"
                "   AND (completed_at IS NULL OR completed_at >= :to) THEN 1 ELSE 0 END),0)"
                "   AS in_progress,"
                " COALESCE(SUM(CASE WHEN completed_at IS NOT NULL AND completed_at < :to"
                "   THEN 1 ELSE 0 END),0) AS completed"
                " FROM course_learning_records WHERE course_id=:course_id"
            ),
            {"course_id": course_id, "to": dates.utc_to},
        )
        .mappings()
        .one()
    )
    return CourseStatisticsDetailData(
        course=course,
        metrics=overview.metrics,
        trends=trends.items,
        videoStatusDistribution=LearningStatusDistribution(
            notStartedCount=int(video_row["not_started"]),
            inProgressCount=int(video_row["in_progress"]),
            completedCount=int(video_row["completed"]),
        ),
        learnerStatusDistribution=LearningStatusDistribution(
            notStartedCount=int(learner_row["not_started"]),
            inProgressCount=int(learner_row["in_progress"]),
            completedCount=int(learner_row["completed"]),
        ),
    )


def list_course_learners(
    db: Session,
    current: CurrentSession,
    course_id: str,
    query: LearnerStatisticsQuery,
) -> LearnerStatisticsListData:
    scope = resolve_scope(current)
    _course_identity(db, scope, course_id)
    clauses = ["clr.course_id=:course_id"]
    params: dict[str, Any] = {"course_id": course_id}
    if query.keyword:
        clauses.append("(u.display_name LIKE :keyword OR u.username LIKE :keyword)")
        params["keyword"] = f"%{query.keyword.strip()}%"
    if query.status:
        clauses.append("clr.status=:status")
        params["status"] = query.status
    where = " AND ".join(clauses)
    total = int(
        db.execute(
            text(
                f"SELECT COUNT(*) FROM course_learning_records clr"
                f" JOIN users u ON u.id=clr.user_id WHERE {where}"
            ),
            params,
        ).scalar_one()
    )
    page_size = query.page_size
    params.update({"limit": page_size, "offset": (query.page - 1) * page_size})
    rows = (
        db.execute(
            text(
                f"""
            SELECT u.id, u.display_name, clr.status, clr.last_learned_at,
                   clr.started_at, clr.completed_at,
                   COUNT(CASE WHEN vp.status='COMPLETED' THEN 1 END) AS completed_count,
             COUNT(v.id) AS total_count
            FROM course_learning_records clr JOIN users u ON u.id=clr.user_id
            LEFT JOIN course_chapters ch ON ch.course_id=clr.course_id AND ch.enabled=1
            LEFT JOIN videos v ON v.chapter_id=ch.id AND v.enabled=1 AND v.status='READY'
            LEFT JOIN video_progress vp ON vp.user_id=clr.user_id
             AND vp.course_id=clr.course_id AND vp.video_id=v.id
            WHERE {where}
            GROUP BY clr.id, u.id, u.display_name, clr.status, clr.last_learned_at,
                     clr.started_at, clr.completed_at
            ORDER BY clr.last_learned_at IS NULL, clr.last_learned_at DESC, u.id ASC
            LIMIT :limit OFFSET :offset
            """
            ),
            params,
        )
        .mappings()
        .all()
    )
    return LearnerStatisticsListData(
        items=[_learner(row) for row in rows],
        total=total,
        page=query.page,
        pageSize=page_size,
        totalPages=(total + page_size - 1) // page_size if total else 0,
    )


def _scoped_courses(scope: Any, query: CourseStatisticsQuery) -> tuple[str, dict[str, Any]]:
    cte, params = scoped_courses(scope, query)
    if not query.keyword:
        return cte, params
    condition = "c.title LIKE :keyword"
    if " WHERE" in cte:
        cte = cte.replace(")", f" AND {condition})", 1)
    else:
        cte = cte.replace(
            "FROM courses c JOIN users u ON u.id = c.lecturer_id",
            "FROM courses c JOIN users u ON u.id = c.lecturer_id WHERE " + condition,
        )
    params["keyword"] = f"%{query.keyword.strip()}%"
    return cte, params


def _course_identity(db: Session, scope: Any, course_id: str) -> CourseIdentity:
    cte, params = scoped_courses(scope, StatisticsQuery(course_id=course_id))
    row = (
        db.execute(
            text(
                cte
                + " SELECT id, title, lecturer_id, lecturer_name FROM scoped_courses WHERE id=:id"
            ),
            {**params, "id": course_id},
        )
        .mappings()
        .first()
    )
    if row is None:
        raise AuthError(404, "COURSE_NOT_FOUND", "Course not found")
    return CourseIdentity(
        id=str(row["id"]),
        title=str(row["title"]),
        lecturer=LecturerRef(id=str(row["lecturer_id"]), displayName=str(row["lecturer_name"])),
    )


def _ranking(row: Any) -> CourseRanking:
    return CourseRanking(
        courseId=str(row["id"]),
        courseTitle=str(row["title"]),
        lecturer=LecturerRef(id=str(row["lecturer_id"]), displayName=str(row["lecturer_name"])),
        learnerCount=int(row["learner_count"]),
        inProgressLearnerCount=int(row["in_progress_count"]),
        completedLearnerCount=int(row["completed_count"]),
        completedVideoCount=int(row["completed_video_count"]),
        ratingCount=int(row["rating_count"]),
        averageRating=_rating(row["average_rating"]),
    )


def _learner(row: Any) -> LearnerStatisticsItem:
    return LearnerStatisticsItem(
        learner=LecturerRef(id=str(row["id"]), displayName=str(row["display_name"])),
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
