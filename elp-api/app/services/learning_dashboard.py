"""学员学习工作台摘要与继续学习选择。"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.schemas.learning_dashboard import (
    ContinueLearningData,
    LearningDashboardData,
    LearningSummary,
)
from app.services.course_catalog import require_learn_permission
from app.services.my_learning import (
    continue_learning_item,
    next_video_details,
    recent_my_learning,
)
from app.services.session import CurrentSession


def get_learning_dashboard(db: Session, current: CurrentSession) -> LearningDashboardData:
    require_learn_permission(current)
    summary_row = db.execute(
        text(
            "SELECT"
            " (SELECT COUNT(*) FROM course_learning_records clr"
            "   JOIN courses c ON c.id = clr.course_id"
            "   WHERE clr.user_id = :user_id AND c.status = 'PUBLISHED'"
            "     AND clr.status = 'IN_PROGRESS') AS learning_course_count,"
            " (SELECT COUNT(*) FROM course_learning_records clr"
            "   JOIN courses c ON c.id = clr.course_id"
            "   WHERE clr.user_id = :user_id AND c.status = 'PUBLISHED'"
            "     AND clr.status = 'COMPLETED') AS completed_course_count,"
            " (SELECT COUNT(*) FROM video_progress vp JOIN courses c ON c.id = vp.course_id"
            "   WHERE vp.user_id = :user_id AND c.status = 'PUBLISHED'"
            "     AND vp.status = 'COMPLETED') AS completed_video_count"
        ),
        {"user_id": current.user.id},
    ).one()
    recent = recent_my_learning(db, current)
    candidate = continue_learning_item(db, current)
    continue_data: ContinueLearningData | None = None
    if candidate is not None and candidate.nextVideoId is not None:
        details = next_video_details(db, current.user.id, candidate.courseId, candidate.nextVideoId)
        if details is not None:
            video_title, position = details
            continue_data = ContinueLearningData(
                courseId=candidate.courseId,
                courseTitle=candidate.courseTitle,
                cover=candidate.cover,
                videoId=candidate.nextVideoId,
                videoTitle=video_title,
                lastPositionSec=position,
                action=candidate.action,
            )

    return LearningDashboardData(
        user={"displayName": current.user.display_name},
        summary=LearningSummary(
            learningCourseCount=int(summary_row[0]),
            completedCourseCount=int(summary_row[1]),
            completedVideoCount=int(summary_row[2]),
        ),
        continueLearning=continue_data,
        recentCourses=recent,
    )
