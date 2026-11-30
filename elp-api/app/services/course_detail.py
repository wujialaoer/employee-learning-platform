"""学员课程详情与启用目录查询。"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.schemas.course_catalog import (
    CourseChapterDirectoryItem,
    CourseDetailData,
    CourseDetailHeader,
    CourseQuizSummary,
    CourseVideoDirectoryItem,
    ViewerCapabilities,
)
from app.services.course_catalog import (
    assist_data,
    cover_data,
    iso_utc,
    learning_summary,
    require_learn_permission,
)
from app.services.permissions import permissions_for_roles
from app.services.session import AuthError, CurrentSession

_DETAIL_SELECT = """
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
       q.id AS quiz_id, q.title AS quiz_title,
       (SELECT COUNT(*) FROM quiz_questions qq
         WHERE qq.quiz_id = q.id) AS quiz_question_count,
       (SELECT COALESCE(SUM(qq.score), 0) FROM quiz_questions qq
         WHERE qq.quiz_id = q.id) AS quiz_total_score
  FROM v_course_catalog vc
  JOIN courses c ON c.id = vc.course_id
  LEFT JOIN quizzes q ON q.course_id = vc.course_id AND q.enabled = 1
 WHERE vc.course_id = :course_id AND c.status = 'PUBLISHED'
"""

_DIRECTORY_SELECT = """
SELECT ch.id AS chapter_id, ch.title AS chapter_title, ch.sort_order AS chapter_sort_order,
       v.id AS video_id, v.title AS video_title, v.duration_sec, v.sort_order AS video_sort_order,
       vp.status AS progress_status, vp.position_sec
  FROM course_chapters ch
  JOIN videos v ON v.chapter_id = ch.id
  LEFT JOIN video_progress vp ON vp.user_id = :user_id AND vp.course_id = :course_id
   AND vp.video_id = v.id
 WHERE ch.course_id = :course_id AND ch.enabled = 1 AND v.enabled = 1 AND v.status = 'READY'
 ORDER BY ch.sort_order, v.sort_order, v.id
"""


def _directory(db: Session, course_id: str, user_id: str) -> list[CourseChapterDirectoryItem]:
    rows = (
        db.execute(text(_DIRECTORY_SELECT), {"course_id": course_id, "user_id": user_id})
        .mappings()
        .all()
    )
    chapters: list[CourseChapterDirectoryItem] = []
    by_id: dict[str, CourseChapterDirectoryItem] = {}
    for row in rows:
        chapter_id = str(row["chapter_id"])
        chapter = by_id.get(chapter_id)
        if chapter is None:
            chapter = CourseChapterDirectoryItem(
                id=chapter_id,
                title=str(row["chapter_title"]),
                sortOrder=int(row["chapter_sort_order"]),
                videos=[],
            )
            by_id[chapter_id] = chapter
            chapters.append(chapter)
        progress_status = row["progress_status"]
        status = (
            "COMPLETED"
            if progress_status == "COMPLETED"
            else "IN_PROGRESS"
            if progress_status is not None
            else "NOT_STARTED"
        )
        chapter.videos.append(
            CourseVideoDirectoryItem(
                id=str(row["video_id"]),
                title=str(row["video_title"]),
                durationSec=int(row["duration_sec"]),
                sortOrder=int(row["video_sort_order"]),
                status=status,
                lastPositionSec=int(row["position_sec"] or 0),
            )
        )
    return chapters


def get_course_detail(db: Session, current: CurrentSession, course_id: str) -> CourseDetailData:
    require_learn_permission(current)
    row = (
        db.execute(text(_DETAIL_SELECT), {"course_id": course_id, "user_id": current.user.id})
        .mappings()
        .first()
    )
    if row is None:
        raise AuthError(404, "COURSE_NOT_FOUND", "Course not found")

    permissions = permissions_for_roles(role.code for role in current.user.roles)
    manageable = current.user.id == str(row["lecturer_id"]) and bool(
        {"course:manage:own", "course:manage:all"} & set(permissions)
    )
    published_at = iso_utc(row["published_at"])
    assert published_at is not None
    quiz = (
        CourseQuizSummary(
            enabled=True,
            title=str(row["quiz_title"]),
            questionCount=int(row["quiz_question_count"]),
            totalScore=int(row["quiz_total_score"] or 0),
        )
        if row["quiz_id"] is not None
        else None
    )
    return CourseDetailData(
        course=CourseDetailHeader(
            id=str(row["course_id"]),
            title=str(row["title"]),
            sensitivity=str(row["sensitivity"]),
            summary=str(row["summary"]),
            category={"id": str(row["category_id"]), "name": str(row["category_name"])},
            lecturer={"id": str(row["lecturer_id"]), "displayName": str(row["lecturer_name"])},
            cover=cover_data(
                str(row["cover_status"]),
                course_id=str(row["course_id"]),
                object_key=(
                    None if row["cover_object_key"] is None else str(row["cover_object_key"])
                ),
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
            publishedAt=published_at,
        ),
        learning=learning_summary(row),
        chapters=_directory(db, course_id, current.user.id),
        quiz=quiz,
        learningAssist=assist_data(str(row["sensitivity"]), row["assist_status"]),
        viewerCapabilities=ViewerCapabilities(
            canLearn=True,
            canRate="review:create" in permissions,
            canComment="review:create" in permissions,
            canReplyComments=(
                "review:create" in permissions
                or (
                    "course:reply:own" in permissions
                    and current.user.id == str(row["lecturer_id"])
                )
            ),
            canTakeQuiz=quiz is not None and "quiz:take" in permissions,
            canManageCourse=manageable,
        ),
    )
