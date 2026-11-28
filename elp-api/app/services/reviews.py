"""学员课程评价查询、提交与公开聚合。"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.models.course import Course
from app.models.course_review import CourseReview
from app.schemas.review import (
    CreateReviewRequest,
    ReviewItem,
    ReviewListData,
    ReviewListQuery,
    ReviewSummary,
)
from app.services.course_catalog import iso_utc, require_learn_permission
from app.services.permissions import permissions_for_roles
from app.services.session import AuthError, CurrentSession

_REVIEW_SELECT = """
SELECT r.id, r.user_id, u.display_name, r.rating, r.content, r.moderation_status,
       r.created_at, rr.content AS reply_content, rr.created_at AS replied_at
  FROM course_reviews r
  JOIN users u ON u.id = r.user_id
  LEFT JOIN review_replies rr ON rr.review_id = r.id
"""


def _published_course(db: Session, current: CurrentSession, course_id: str) -> None:
    require_learn_permission(current)
    course = db.scalar(select(Course).where(Course.id == course_id, Course.status == "PUBLISHED"))
    if course is None:
        raise AuthError(404, "COURSE_NOT_FOUND", "Course not found")


def _item(row: Any) -> ReviewItem:
    created_at = iso_utc(row["created_at"])
    replied_at = iso_utc(row["replied_at"])
    assert created_at is not None
    return ReviewItem(
        id=str(row["id"]),
        user={"id": str(row["user_id"]), "displayName": str(row["display_name"])},
        rating=int(row["rating"]),
        content=str(row["content"]),
        reply=(
            None
            if row["reply_content"] is None or replied_at is None
            else {"content": str(row["reply_content"]), "repliedAt": replied_at}
        ),
        createdAt=created_at,
        moderationStatus=str(row["moderation_status"]),
    )


def list_reviews(
    db: Session, current: CurrentSession, course_id: str, query: ReviewListQuery
) -> ReviewListData:
    _published_course(db, current, course_id)
    summary_row = db.execute(
        text(
            "SELECT COUNT(*) AS review_count, AVG(rating) AS average_rating,"
            " COALESCE(SUM(rating = 1), 0) AS one, COALESCE(SUM(rating = 2), 0) AS two,"
            " COALESCE(SUM(rating = 3), 0) AS three, COALESCE(SUM(rating = 4), 0) AS four,"
            " COALESCE(SUM(rating = 5), 0) AS five FROM course_reviews"
            " WHERE course_id = :course_id AND moderation_status = 'VISIBLE'"
        ),
        {"course_id": course_id},
    ).mappings().one()
    summary = ReviewSummary(
        averageRating=(
            None
            if summary_row["average_rating"] is None
            else round(float(summary_row["average_rating"]), 1)
        ),
        reviewCount=int(summary_row["review_count"]),
        ratingDistribution={
            "1": int(summary_row["one"]),
            "2": int(summary_row["two"]),
            "3": int(summary_row["three"]),
            "4": int(summary_row["four"]),
            "5": int(summary_row["five"]),
        },
    )

    my_row = db.execute(
        text(f"{_REVIEW_SELECT} WHERE r.course_id = :course_id AND r.user_id = :user_id"),
        {"course_id": course_id, "user_id": current.user.id},
    ).mappings().first()
    params: dict[str, object] = {"course_id": course_id}
    rating_clause = ""
    if query.rating is not None:
        rating_clause = " AND r.rating = :rating"
        params["rating"] = query.rating
    total = int(
        db.execute(
            text(
                "SELECT COUNT(*) FROM course_reviews r WHERE r.course_id = :course_id"
                " AND r.moderation_status = 'VISIBLE'" + rating_clause
            ),
            params,
        ).scalar_one()
    )
    statement = (
        f"{_REVIEW_SELECT} WHERE r.course_id = :course_id"
        " AND r.moderation_status = 'VISIBLE'"
        f"{rating_clause} ORDER BY r.created_at DESC, r.id DESC LIMIT :limit OFFSET :offset"
    )
    params["limit"] = query.pageSize
    params["offset"] = (query.page - 1) * query.pageSize
    rows = db.execute(text(statement), params).mappings().all()
    return ReviewListData(
        summary=summary,
        myReview=None if my_row is None else _item(my_row),
        items=[_item(row) for row in rows],
        total=total,
        page=query.page,
        pageSize=query.pageSize,
        totalPages=(total + query.pageSize - 1) // query.pageSize if total else 0,
    )


def create_review(
    db: Session, current: CurrentSession, course_id: str, payload: CreateReviewRequest
) -> ReviewItem:
    _published_course(db, current, course_id)
    permissions = permissions_for_roles(role.code for role in current.user.roles)
    if "review:create" not in permissions:
        raise AuthError(403, "FORBIDDEN", "Review creation permission is required")
    review = CourseReview(
        course_id=course_id,
        user_id=current.user.id,
        rating=payload.rating,
        content=payload.content,
        moderation_status="VISIBLE",
        moderation_version=0,
        version=0,
    )
    try:
        db.add(review)
        db.commit()
    except DBAPIError as exc:
        db.rollback()
        original = getattr(exc, "orig", exc)
        args = tuple(getattr(original, "args", ()) or ())
        if args and args[0] == 1062 and "uk_course_reviews_user_course" in str(original):
            raise AuthError(409, "REVIEW_ALREADY_EXISTS", "Review already exists") from exc
        raise
    row = db.execute(
        text(f"{_REVIEW_SELECT} WHERE r.id = :review_id"), {"review_id": review.id}
    ).mappings().one()
    return _item(row)
