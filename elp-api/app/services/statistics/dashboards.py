"""平台工作台与统计概况（1222 核心闭环，无趋势/排行/对比与百分比）。"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.schemas.statistics import (
    AdminAuditRecord,
    AdminDashboardData,
    AdminDashboardSummary,
    CommentSummary,
    LearningStatusDistribution,
    LecturerRef,
    Metrics,
    StatisticsOverviewData,
    StatisticsQuery,
)
from app.services.ratings import VISIBLE_RATING_FILTER
from app.services.session import AuthError, CurrentSession
from app.services.statistics.common import query_window, resolve_scope, scoped_courses


def admin_dashboard(db: Session, current: CurrentSession) -> AdminDashboardData:
    scope = resolve_scope(current)
    if scope.mode != "ALL_COURSES":
        raise AuthError(403, "FORBIDDEN", "Administrator statistics scope is required")
    summary_row = (
        db.execute(
            text(
                "SELECT"
                " (SELECT COUNT(*) FROM courses WHERE status='PENDING_REVIEW')"
                " AS pending_review_count,"
                " (SELECT COUNT(*) FROM courses) AS course_count,"
                " (SELECT COUNT(*) FROM courses WHERE status='PUBLISHED')"
                " AS published_course_count,"
                " (SELECT COUNT(DISTINCT user_id) FROM learning_sessions) AS learner_count,"
                " (SELECT COUNT(*) FROM course_comments"
                " WHERE parent_id IS NULL AND moderation_status='HIDDEN')"
                "   AS pending_moderation_count"
            )
        )
        .mappings()
        .one()
    )
    distribution_rows = (
        db.execute(
            text("SELECT status, COUNT(*) AS count FROM course_learning_records GROUP BY status")
        )
        .mappings()
        .all()
    )
    distribution = {"NOT_STARTED": 0, "IN_PROGRESS": 0, "COMPLETED": 0}
    for row in distribution_rows:
        distribution[str(row["status"])] = int(row["count"])
    audit_rows = (
        db.execute(
            text(
                "SELECT ar.id, ar.course_id, c.title AS course_title,"
                " c.lecturer_id, lec.display_name AS lecturer_name,"
                " ar.action, ar.operator_id, u.display_name AS operator_name,"
                " ar.from_status, ar.to_status, ar.course_version, ar.reason, ar.created_at"
                " FROM course_audit_records ar"
                " JOIN courses c ON c.id = ar.course_id"
                " JOIN users lec ON lec.id = c.lecturer_id"
                " JOIN users u ON u.id = ar.operator_id"
                " ORDER BY ar.created_at DESC, ar.id DESC LIMIT 10"
            )
        )
        .mappings()
        .all()
    )
    return AdminDashboardData(
        summary=AdminDashboardSummary(
            pendingReviewCount=int(summary_row["pending_review_count"]),
            courseCount=int(summary_row["course_count"]),
            publishedCourseCount=int(summary_row["published_course_count"]),
            learnerCount=int(summary_row["learner_count"]),
            pendingModerationCount=int(summary_row["pending_moderation_count"]),
        ),
        learningStatusDistribution=LearningStatusDistribution(
            notStartedCount=distribution["NOT_STARTED"],
            inProgressCount=distribution["IN_PROGRESS"],
            completedCount=distribution["COMPLETED"],
        ),
        recentAuditRecords=[_audit_record(row) for row in audit_rows],
    )


def statistics_overview(
    db: Session, current: CurrentSession, query: StatisticsQuery
) -> StatisticsOverviewData:
    scope = resolve_scope(current)
    dates = query_window(query)
    cte, params = scoped_courses(scope, query)
    all_time = dates.utc_from is None or dates.utc_to is None
    if not all_time:
        params.update({"from": dates.utc_from, "to": dates.utc_to})
        session_cond = "ls.started_at >= :from AND ls.started_at < :to"
        in_progress_cond = (
            "clr.started_at < :to AND (clr.completed_at IS NULL OR clr.completed_at >= :to)"
        )
        completed_cond = "clr.completed_at >= :from AND clr.completed_at < :to"
        video_completed_cond = "vp.completed_at >= :from AND vp.completed_at < :to"
        rating_cond = "r.created_at >= :from AND r.created_at < :to"
        comment_cond = "r.created_at >= :from AND r.created_at < :to"
        dist_not_started = "vp.id IS NULL OR vp.last_watched_at >= :to"
        dist_in_progress = (
            "vp.id IS NOT NULL AND vp.last_watched_at < :to"
            " AND (vp.completed_at IS NULL OR vp.completed_at >= :to)"
        )
        dist_completed = "vp.completed_at IS NOT NULL AND vp.completed_at < :to"
        dist_where = "clr.started_at < :to"
    else:
        session_cond = "1=1"
        in_progress_cond = "clr.status = 'IN_PROGRESS'"
        completed_cond = "clr.status = 'COMPLETED'"
        video_completed_cond = "vp.status = 'COMPLETED'"
        rating_cond = "1=1"
        comment_cond = "1=1"
        dist_not_started = "vp.id IS NULL OR vp.status = 'NOT_STARTED'"
        dist_in_progress = "vp.status = 'IN_PROGRESS'"
        dist_completed = "vp.status = 'COMPLETED'"
        dist_where = "clr.started_at IS NOT NULL"

    metrics_row = (
        db.execute(
            text(
                cte
                + f"""
            SELECT
             (SELECT COUNT(DISTINCT ls.user_id) FROM learning_sessions ls
               JOIN scoped_courses s ON s.id=ls.course_id
               WHERE {session_cond}) AS learner_count,
             (SELECT COUNT(*) FROM learning_sessions ls
               JOIN scoped_courses s ON s.id=ls.course_id
               WHERE {session_cond}) AS session_count,
             (SELECT COUNT(DISTINCT clr.user_id) FROM course_learning_records clr
               JOIN scoped_courses s ON s.id=clr.course_id
               WHERE {in_progress_cond}) AS in_progress_count,
             (SELECT COUNT(DISTINCT clr.user_id) FROM course_learning_records clr
               JOIN scoped_courses s ON s.id=clr.course_id
               WHERE {completed_cond}) AS completed_learner_count,
             (SELECT COUNT(*) FROM (
                SELECT DISTINCT vp.user_id, vp.video_id FROM video_progress vp
                JOIN scoped_courses s ON s.id=vp.course_id
                JOIN videos v ON v.id=vp.video_id
                JOIN course_chapters ch ON ch.id=v.chapter_id
                WHERE ch.enabled=1 AND v.enabled=1 AND v.status='READY'
                  AND {video_completed_cond}
              ) completed_videos) AS completed_video_count,
             (SELECT COUNT(*) FROM course_ratings r JOIN scoped_courses s ON s.id=r.course_id
               WHERE {rating_cond} AND {VISIBLE_RATING_FILTER}) AS rating_count,
             (SELECT AVG(r.rating) FROM course_ratings r JOIN scoped_courses s ON s.id=r.course_id
               WHERE {rating_cond} AND {VISIBLE_RATING_FILTER}) AS average_rating
            """
            ),
            params,
        )
        .mappings()
        .one()
    )
    distribution_row = (
        db.execute(
            text(
                cte
                + f"""
            SELECT
             COALESCE(SUM(CASE WHEN {dist_not_started} THEN 1 ELSE 0 END),0) AS not_started,
             COALESCE(SUM(CASE WHEN {dist_in_progress} THEN 1 ELSE 0 END),0) AS in_progress,
             COALESCE(SUM(CASE WHEN {dist_completed} THEN 1 ELSE 0 END),0) AS completed
            FROM course_learning_records clr
            JOIN scoped_courses s ON s.id=clr.course_id
            JOIN course_chapters ch ON ch.course_id=s.id AND ch.enabled=1
            JOIN videos v ON v.chapter_id=ch.id AND v.enabled=1 AND v.status='READY'
            LEFT JOIN video_progress vp ON vp.user_id=clr.user_id
             AND vp.course_id=clr.course_id AND vp.video_id=v.id
            WHERE {dist_where}
            """
            ),
            params,
        )
        .mappings()
        .one()
    )
    review_row = (
        db.execute(
            text(
                cte
                + f"""
            SELECT
             COALESCE(SUM(CASE WHEN r.moderation_status='VISIBLE' THEN 1 ELSE 0 END),0)
               AS visible_count,
             COALESCE(SUM(CASE WHEN r.moderation_status='HIDDEN' THEN 1 ELSE 0 END),0)
               AS hidden_count
            FROM course_comments r JOIN scoped_courses s ON s.id=r.course_id
            WHERE r.parent_id IS NULL AND {comment_cond}
            """
            ),
            params,
        )
        .mappings()
        .one()
    )
    return StatisticsOverviewData(
        scope=scope.mode,
        dateRange={"from": dates.start, "to": dates.end},
        metrics=Metrics(
            learnerCount=int(metrics_row["learner_count"]),
            learningSessionCount=int(metrics_row["session_count"]),
            inProgressLearnerCount=int(metrics_row["in_progress_count"]),
            completedLearnerCount=int(metrics_row["completed_learner_count"]),
            completedVideoCount=int(metrics_row["completed_video_count"]),
            ratingCount=int(metrics_row["rating_count"]),
            averageRating=_rating(metrics_row["average_rating"]),
        ),
        learningStatusDistribution=LearningStatusDistribution(
            notStartedCount=int(distribution_row["not_started"]),
            inProgressCount=int(distribution_row["in_progress"]),
            completedCount=int(distribution_row["completed"]),
        ),
        commentSummary=CommentSummary(
            visibleCount=int(review_row["visible_count"]),
            hiddenCount=int(review_row["hidden_count"]),
        ),
    )


def _rating(value: object) -> float | None:
    if value is None:
        return None
    return float(Decimal(str(value)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def _audit_record(row: Any) -> AdminAuditRecord:
    created = row["created_at"]
    if isinstance(created, datetime):
        aware = created.replace(tzinfo=UTC) if created.tzinfo is None else created.astimezone(UTC)
        created_at = aware.isoformat().replace("+00:00", "Z")
    else:
        created_at = str(created)
    return AdminAuditRecord(
        id=str(row["id"]),
        courseId=str(row["course_id"]),
        courseTitle=str(row["course_title"]),
        lecturer=LecturerRef(
            id=str(row["lecturer_id"]),
            displayName=str(row["lecturer_name"]),
        ),
        action=str(row["action"]),
        operator=LecturerRef(
            id=str(row["operator_id"]),
            displayName=str(row["operator_name"]),
        ),
        fromStatus=None if row["from_status"] is None else str(row["from_status"]),
        toStatus=str(row["to_status"]),
        courseVersion=int(row["course_version"]),
        reason=None if row["reason"] is None else str(row["reason"]),
        createdAt=created_at,
    )
