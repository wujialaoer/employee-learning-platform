"""课程统计列表（1222 核心闭环，API 设计 §12.3）。"""

from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.schemas.course_statistics import CourseStatisticsListData, CourseStatisticsQuery
from app.schemas.statistics import CategoryRef, CourseRanking, LecturerRef
from app.services.ratings import VISIBLE_RATING_FILTER
from app.services.session import CurrentSession
from app.services.statistics.common import query_window, resolve_scope, scoped_courses
from app.services.statistics.dashboards import _rating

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
    all_time = dates.utc_from is None or dates.utc_to is None
    if not all_time:
        params.update({"from": dates.utc_from, "to": dates.utc_to})
        session_cond = "started_at >= :from AND started_at < :to"
        in_progress_cond = "started_at < :to AND (completed_at IS NULL OR completed_at >= :to)"
        completed_cond = "completed_at >= :from AND completed_at < :to"
        video_completed_cond = "vp.completed_at >= :from AND vp.completed_at < :to"
        rating_cond = "r.created_at >= :from AND r.created_at < :to"
    else:
        session_cond = "1=1"
        in_progress_cond = "status = 'IN_PROGRESS'"
        completed_cond = "status = 'COMPLETED'"
        video_completed_cond = "vp.status = 'COMPLETED'"
        rating_cond = "1=1"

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
            SELECT s.id, s.title, s.status, s.category_id, s.category_name,
             s.lecturer_id, s.lecturer_name,
             COALESCE(l.learner_count,0) AS learner_count,
             COALESCE(l.session_count,0) AS session_count,
             COALESCE(p.in_progress_count,0) AS in_progress_count,
             COALESCE(c.completed_count,0) AS completed_count,
             COALESCE(v.completed_video_count,0) AS completed_video_count,
             COALESCE(r.rating_count,0) AS rating_count, r.average_rating
            FROM scoped_courses s
            LEFT JOIN (
             SELECT course_id, COUNT(DISTINCT user_id) AS learner_count,
                    COUNT(*) AS session_count
             FROM learning_sessions WHERE {session_cond}
             GROUP BY course_id
            ) l ON l.course_id=s.id
            LEFT JOIN (
             SELECT course_id, COUNT(DISTINCT user_id) AS in_progress_count
             FROM course_learning_records
             WHERE {in_progress_cond}
             GROUP BY course_id
            ) p ON p.course_id=s.id
            LEFT JOIN (
             SELECT course_id, COUNT(DISTINCT user_id) AS completed_count
             FROM course_learning_records
             WHERE {completed_cond}
             GROUP BY course_id
            ) c ON c.course_id=s.id
            LEFT JOIN (
             SELECT vp.course_id, COUNT(DISTINCT vp.user_id, vp.video_id)
               AS completed_video_count
             FROM video_progress vp JOIN videos v ON v.id=vp.video_id
             JOIN course_chapters ch ON ch.id=v.chapter_id
             WHERE ch.enabled=1 AND v.enabled=1 AND v.status='READY'
               AND {video_completed_cond}
             GROUP BY vp.course_id
            ) v ON v.course_id=s.id
            LEFT JOIN (
             SELECT r.course_id, COUNT(*) AS rating_count, AVG(r.rating) AS average_rating
             FROM course_ratings r
             WHERE {rating_cond} AND {VISIBLE_RATING_FILTER}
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


def _scoped_courses(scope: Any, query: CourseStatisticsQuery) -> tuple[str, dict[str, Any]]:
    cte, params = scoped_courses(scope, query)
    if not query.keyword:
        return cte, params
    condition = "c.title LIKE :keyword"
    if " WHERE" in cte:
        cte = cte.replace(")", f" AND {condition})", 1)
    else:
        cte = cte.replace(
            "JOIN course_categories cat ON cat.id = c.category_id",
            "JOIN course_categories cat ON cat.id = c.category_id WHERE " + condition,
        )
    params["keyword"] = f"%{query.keyword.strip()}%"
    return cte, params


def _ranking(row: Any) -> CourseRanking:
    return CourseRanking(
        courseId=str(row["id"]),
        courseTitle=str(row["title"]),
        category=CategoryRef(id=str(row["category_id"]), name=str(row["category_name"])),
        lecturer=LecturerRef(id=str(row["lecturer_id"]), displayName=str(row["lecturer_name"])),
        status=str(row["status"]),
        learnerCount=int(row["learner_count"]),
        learningSessionCount=int(row["session_count"]),
        inProgressLearnerCount=int(row["in_progress_count"]),
        completedLearnerCount=int(row["completed_count"]),
        completedVideoCount=int(row["completed_video_count"]),
        ratingCount=int(row["rating_count"]),
        averageRating=_rating(row["average_rating"]),
    )
