"""平台工作台、统计概况与按日趋势。"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.schemas.statistics import (
    AdminAuditRecord,
    AdminDashboardData,
    AdminDashboardSummary,
    CommentSummary,
    CompletedCourseComparison,
    CourseRanking,
    LearningStatusDistribution,
    LecturerRef,
    Metrics,
    StatisticsOverviewData,
    StatisticsQuery,
    StatisticsTrendData,
    TrendItem,
    TrendQuery,
)
from app.services.session import AuthError, CurrentSession
from app.services.statistics.common import (
    query_window,
    resolve_scope,
    scoped_courses,
    shanghai_offset_minutes,
)

_VALID_VIDEO_JOIN = (
    " JOIN course_chapters ch ON ch.course_id = s.id AND ch.enabled = 1"
    " JOIN videos v ON v.chapter_id = ch.id AND v.enabled = 1 AND v.status = 'READY'"
)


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
                # pendingModerationCount = 已隐藏且未恢复的根评论数（D-046 口径）。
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
                "SELECT ar.id, ar.course_id, c.title AS course_title, ar.action, ar.operator_id,"
                " u.display_name, ar.from_status, ar.to_status, ar.reason, ar.created_at"
                " FROM course_audit_records ar JOIN courses c ON c.id = ar.course_id"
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
    params.update({"from": dates.utc_from, "to": dates.utc_to})
    metrics_row = (
        db.execute(
            text(
                cte
                + """
            SELECT
             (SELECT COUNT(DISTINCT ls.user_id) FROM learning_sessions ls
               JOIN scoped_courses s ON s.id=ls.course_id
               WHERE ls.started_at >= :from AND ls.started_at < :to) AS learner_count,
             (SELECT COUNT(*) FROM learning_sessions ls
               JOIN scoped_courses s ON s.id=ls.course_id
               WHERE ls.started_at >= :from AND ls.started_at < :to) AS session_count,
             (SELECT COUNT(DISTINCT clr.user_id) FROM course_learning_records clr
               JOIN scoped_courses s ON s.id=clr.course_id
               WHERE clr.started_at < :to
                 AND (clr.completed_at IS NULL OR clr.completed_at >= :to))
               AS in_progress_count,
             (SELECT COUNT(DISTINCT clr.user_id) FROM course_learning_records clr
               JOIN scoped_courses s ON s.id=clr.course_id
               WHERE clr.completed_at >= :from AND clr.completed_at < :to)
               AS completed_learner_count,
             (SELECT COUNT(*) FROM (
                SELECT DISTINCT vp.user_id, vp.video_id FROM video_progress vp
                JOIN scoped_courses s ON s.id=vp.course_id
                JOIN videos v ON v.id=vp.video_id
                JOIN course_chapters ch ON ch.id=v.chapter_id
                WHERE ch.enabled=1 AND v.enabled=1 AND v.status='READY'
                  AND vp.completed_at >= :from AND vp.completed_at < :to
              ) completed_videos) AS completed_video_count,
             (SELECT COUNT(*) FROM course_ratings r JOIN scoped_courses s ON s.id=r.course_id
               WHERE r.created_at >= :from AND r.created_at < :to
                 AND NOT EXISTS (SELECT 1 FROM course_comments c WHERE c.course_id=r.course_id AND c.user_id=r.user_id AND c.parent_id IS NULL AND c.moderation_status='HIDDEN')) AS rating_count,
             (SELECT AVG(r.rating) FROM course_ratings r JOIN scoped_courses s ON s.id=r.course_id
               WHERE r.created_at >= :from AND r.created_at < :to
                 AND NOT EXISTS (SELECT 1 FROM course_comments c WHERE c.course_id=r.course_id AND c.user_id=r.user_id AND c.parent_id IS NULL AND c.moderation_status='HIDDEN')) AS average_rating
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
    review_row = (
        db.execute(
            text(
                cte
                + """
            SELECT
             COALESCE(SUM(CASE WHEN r.moderation_status='VISIBLE' THEN 1 ELSE 0 END),0)
               AS visible_count,
             COALESCE(SUM(CASE WHEN r.moderation_status='HIDDEN' THEN 1 ELSE 0 END),0)
               AS hidden_count
            FROM course_comments r JOIN scoped_courses s ON s.id=r.course_id
            WHERE r.parent_id IS NULL AND r.created_at >= :from AND r.created_at < :to
            """
            ),
            params,
        )
        .mappings()
        .one()
    )
    rankings = _rankings(db, cte, params)
    previous = dates.previous
    comparison_params = dict(params, previous_from=previous.utc_from, previous_to=previous.utc_to)
    comparisons = _comparisons(db, cte, comparison_params)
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
        courseRankings=rankings,
        completedCourseComparison=comparisons,
        commentSummary=CommentSummary(
            visibleCount=int(review_row["visible_count"]),
            hiddenCount=int(review_row["hidden_count"]),
        ),
    )


def statistics_trends(
    db: Session, current: CurrentSession, query: TrendQuery
) -> StatisticsTrendData:
    scope = resolve_scope(current)
    dates = query_window(query)
    cte, params = scoped_courses(scope, query)
    params.update({"from": dates.utc_from, "to": dates.utc_to})
    # 分桶时区与日期窗口共用 Asia/Shanghai 派生的偏移，避免 SQL 里再写死 +8 小时。
    tz_minutes = shanghai_offset_minutes()
    rows = (
        db.execute(
            text(
                cte
                + f"""
            SELECT day, SUM(learner_count) AS learner_count,
                   SUM(session_count) AS session_count,
                   SUM(completed_video_count) AS completed_video_count
            FROM (
             SELECT DATE(DATE_ADD(ls.started_at, INTERVAL {tz_minutes} MINUTE)) AS day,
                    COUNT(DISTINCT ls.user_id) AS learner_count,
                    COUNT(*) AS session_count, 0 AS completed_video_count
             FROM learning_sessions ls JOIN scoped_courses s ON s.id=ls.course_id
             WHERE ls.started_at >= :from AND ls.started_at < :to
             GROUP BY day
             UNION ALL
             SELECT DATE(DATE_ADD(vp.completed_at, INTERVAL {tz_minutes} MINUTE)) AS day,
                    0 AS learner_count, 0 AS session_count,
                    COUNT(DISTINCT vp.user_id, vp.video_id) AS completed_video_count
             FROM video_progress vp JOIN scoped_courses s ON s.id=vp.course_id
             JOIN videos v ON v.id=vp.video_id
             JOIN course_chapters ch ON ch.id=v.chapter_id
             WHERE ch.enabled=1 AND v.enabled=1 AND v.status='READY'
               AND vp.completed_at >= :from AND vp.completed_at < :to
             GROUP BY day
            ) daily
            GROUP BY day ORDER BY day
            """
            ),
            params,
        )
        .mappings()
        .all()
    )
    by_date = {row["day"]: row for row in rows}
    items: list[TrendItem] = []
    current_day = dates.start
    while current_day <= dates.end:
        row = by_date.get(current_day)
        items.append(
            TrendItem(
                date=current_day,
                learnerCount=int(row["learner_count"]) if row else 0,
                learningSessionCount=int(row["session_count"]) if row else 0,
                completedVideoCount=int(row["completed_video_count"]) if row else 0,
            )
        )
        current_day += timedelta(days=1)
    return StatisticsTrendData(items=items)


def _rankings(db: Session, cte: str, params: dict[str, Any]) -> list[CourseRanking]:
    rows = (
        db.execute(
            text(
                cte
                + """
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
            ORDER BY learner_count DESC, s.id ASC LIMIT 10
            """
            ),
            params,
        )
        .mappings()
        .all()
    )
    return [_ranking(row) for row in rows]


def _comparisons(db: Session, cte: str, params: dict[str, Any]) -> list[CompletedCourseComparison]:
    rows = (
        db.execute(
            text(
                cte
                + """
            SELECT s.id, s.title,
             COALESCE(c.completed_count,0) AS completed_count,
             COALESCE(p.previous_count,0) AS previous_count
            FROM scoped_courses s
            LEFT JOIN (
             SELECT course_id, COUNT(DISTINCT user_id) AS completed_count
             FROM course_learning_records
             WHERE completed_at >= :from AND completed_at < :to
             GROUP BY course_id
            ) c ON c.course_id=s.id
            LEFT JOIN (
             SELECT course_id, COUNT(DISTINCT user_id) AS previous_count
             FROM course_learning_records
             WHERE completed_at >= :previous_from AND completed_at < :previous_to
             GROUP BY course_id
            ) p ON p.course_id=s.id
            ORDER BY completed_count DESC, s.id ASC LIMIT 10
            """
            ),
            params,
        )
        .mappings()
        .all()
    )
    return [
        CompletedCourseComparison(
            courseId=str(row["id"]),
            courseTitle=str(row["title"]),
            completedLearnerCount=int(row["completed_count"]),
            previousCompletedLearnerCount=int(row["previous_count"]),
        )
        for row in rows
    ]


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


def _audit_record(row: Any) -> AdminAuditRecord:
    created = row["created_at"]
    if isinstance(created, datetime):
        created = created.replace(tzinfo=UTC).isoformat().replace("+00:00", "Z")
    return AdminAuditRecord(
        id=str(row["id"]),
        courseId=str(row["course_id"]),
        courseTitle=str(row["course_title"]),
        action=str(row["action"]),
        operator=LecturerRef(id=str(row["operator_id"]), displayName=str(row["display_name"])),
        fromStatus=None if row["from_status"] is None else str(row["from_status"]),
        toStatus=str(row["to_status"]),
        reason=None if row["reason"] is None else str(row["reason"]),
        createdAt=str(created),
    )


def _rating(value: object) -> float | None:
    if value is None:
        return None
    return float(Decimal(str(value)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
