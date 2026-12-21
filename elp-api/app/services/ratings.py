"""课程评分查询与更新（严格对齐任务书 1210：隐藏评价不计入平均评分，恢复后重新计入）。"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from uuid import uuid4

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.course import Course
from app.schemas.rating import RatingData, RatingSummary, SaveRatingRequest
from app.services.course_catalog import require_learn_permission
from app.services.permissions import permissions_for_roles
from app.services.session import AuthError, CurrentSession

# 隐藏评价联动口径：当某用户在该课程下存在被管理员隐藏的根评价（moderation_status='HIDDEN'）时，
# 其评分暂不进入公开平均评分与评分分布；恢复为 VISIBLE 后自动重新计入。
_VISIBLE_RATING_FILTER = (
    " AND NOT EXISTS ("
    "   SELECT 1 FROM course_comments c"
    "   WHERE c.course_id = r.course_id"
    "     AND c.user_id = r.user_id"
    "     AND c.parent_id IS NULL"
    "     AND c.moderation_status = 'HIDDEN'"
    " )"
)


def _published_course(
    db: Session, current: CurrentSession, course_id: str, *, for_update: bool = False
) -> None:
    require_learn_permission(current)
    statement = select(Course).where(Course.id == course_id)
    if for_update:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    course = db.scalar(statement)
    if course is None or course.status != "PUBLISHED":
        raise AuthError(404, "COURSE_NOT_FOUND", "Course not found")


def _rating(value: object) -> float | None:
    if value is None:
        return None
    return float(Decimal(str(value)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def get_rating(db: Session, current: CurrentSession, course_id: str) -> RatingData:
    _published_course(db, current, course_id)
    summary_row = db.execute(
        text(
            "SELECT COUNT(*) AS rating_count, AVG(r.rating) AS average_rating"
            " FROM course_ratings r"
            " WHERE r.course_id = :course_id"
            + _VISIBLE_RATING_FILTER
        ),
        {"course_id": course_id},
    ).mappings().one()
    distribution_rows = db.execute(
        text(
            "SELECT r.rating, COUNT(*) AS count FROM course_ratings r"
            " WHERE r.course_id = :course_id"
            + _VISIBLE_RATING_FILTER
            + " GROUP BY r.rating"
        ),
        {"course_id": course_id},
    ).mappings().all()
    distribution = {str(score): 0 for score in range(1, 11)}
    for row in distribution_rows:
        distribution[str(int(row["rating"]))] = int(row["count"])
    my_rating = db.execute(
        text(
            "SELECT rating FROM course_ratings"
            " WHERE course_id = :course_id AND user_id = :user_id"
        ),
        {"course_id": course_id, "user_id": current.user.id},
    ).scalar_one_or_none()
    return RatingData(
        summary=RatingSummary(
            averageRating=_rating(summary_row["average_rating"]),
            ratingCount=int(summary_row["rating_count"]),
            ratingDistribution=distribution,
        ),
        myRating=None if my_rating is None else int(my_rating),
    )


def save_rating(
    db: Session, current: CurrentSession, course_id: str, payload: SaveRatingRequest
) -> RatingData:
    _published_course(db, current, course_id, for_update=True)
    permissions = permissions_for_roles(role.code for role in current.user.roles)
    if "review:create" not in permissions:
        raise AuthError(403, "FORBIDDEN", "Rating permission is required")
    existing = db.execute(
        text(
            "SELECT id FROM course_ratings"
            " WHERE course_id = :course_id AND user_id = :user_id"
        ),
        {"course_id": course_id, "user_id": current.user.id},
    ).scalar_one_or_none()
    if existing is not None:
        raise AuthError(409, "RATING_ALREADY_EXISTS", "Each user can rate a course only once")
    try:
        db.execute(
            text(
                "INSERT INTO course_ratings (id, course_id, user_id, rating)"
                " VALUES (:id, :course_id, :user_id, :rating)"
            ),
            {
                "id": str(uuid4()),
                "course_id": course_id,
                "user_id": current.user.id,
                "rating": payload.rating,
            },
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        original = getattr(exc, "orig", None)
        arguments = getattr(original, "args", ())
        if arguments and arguments[0] == 1062:
            raise AuthError(
                409, "RATING_ALREADY_EXISTS", "Each user can rate a course only once"
            ) from exc
        raise
    return get_rating(db, current, course_id)
