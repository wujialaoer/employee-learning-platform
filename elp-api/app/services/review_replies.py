"""讲师本人课程评价查询与单条回复维护。"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.models.review_reply import ReviewReply
from app.schemas.course import naive_utc
from app.schemas.review_reply import (
    ManagementReviewItem,
    ManagementReviewListData,
    ManagementReviewQuery,
    ReplyRequest,
    ReviewReplyData,
)
from app.services.course_catalog import iso_utc
from app.services.media_cleanup import write_operation_log
from app.services.permissions import permissions_for_roles
from app.services.session import AuthError, CurrentSession

_SELECT = """
SELECT r.id, r.course_id, c.title AS course_title, r.user_id, u.display_name,
       r.rating, r.content, r.moderation_status, r.version, r.created_at,
       rr.content AS reply_content, rr.version AS reply_version, rr.created_at AS replied_at
  FROM course_reviews r
  JOIN courses c ON c.id = r.course_id
  JOIN users u ON u.id = r.user_id
  LEFT JOIN review_replies rr ON rr.review_id = r.id
"""


def _require_permission(current: CurrentSession) -> None:
    permissions = permissions_for_roles(role.code for role in current.user.roles)
    if "course:reply:own" not in permissions:
        raise AuthError(403, "FORBIDDEN", "Review reply permission is required")


def _item(row: Any) -> ManagementReviewItem:
    created_at = iso_utc(row["created_at"])
    replied_at = iso_utc(row["replied_at"])
    assert created_at is not None
    return ManagementReviewItem(
        id=str(row["id"]),
        course={"id": str(row["course_id"]), "title": str(row["course_title"])},
        user={"id": str(row["user_id"]), "displayName": str(row["display_name"])},
        rating=int(row["rating"]),
        content=str(row["content"]),
        moderationStatus=str(row["moderation_status"]),
        version=int(row["version"]),
        reply=(
            None
            if row["reply_content"] is None or replied_at is None
            else ReviewReplyData(
                content=str(row["reply_content"]),
                version=int(row["reply_version"]),
                repliedAt=replied_at,
            )
        ),
        createdAt=created_at,
    )


def list_management_reviews(
    db: Session, current: CurrentSession, query: ManagementReviewQuery
) -> ManagementReviewListData:
    _require_permission(current)
    clauses = ["c.lecturer_id = :lecturer_id"]
    params: dict[str, object] = {"lecturer_id": current.user.id}
    if query.courseId:
        clauses.append("r.course_id = :course_id")
        params["course_id"] = query.courseId
    if query.rating is not None:
        clauses.append("r.rating = :rating")
        params["rating"] = query.rating
    if query.replied is True:
        clauses.append("rr.id IS NOT NULL")
    elif query.replied is False:
        clauses.append("rr.id IS NULL")
    if query.createdFrom is not None:
        clauses.append("r.created_at >= :created_from")
        params["created_from"] = naive_utc(query.createdFrom)
    if query.createdTo is not None:
        clauses.append("r.created_at <= :created_to")
        params["created_to"] = naive_utc(query.createdTo)
    where = " AND ".join(clauses)
    total = int(
        db.execute(
            text(
                "SELECT COUNT(*) FROM course_reviews r JOIN courses c ON c.id = r.course_id"
                " LEFT JOIN review_replies rr ON rr.review_id = r.id WHERE " + " AND ".join(clauses)
            ),
            params,
        ).scalar_one()
    )
    statement = (
        f"{_SELECT} WHERE {where} ORDER BY r.created_at DESC, r.id DESC"
        " LIMIT :limit OFFSET :offset"
    )
    params["limit"] = query.pageSize
    params["offset"] = (query.page - 1) * query.pageSize
    rows = db.execute(text(statement), params).mappings().all()
    return ManagementReviewListData(
        items=[_item(row) for row in rows],
        total=total,
        page=query.page,
        pageSize=query.pageSize,
        totalPages=(total + query.pageSize - 1) // query.pageSize if total else 0,
    )


def put_reply(
    db: Session,
    current: CurrentSession,
    review_id: str,
    payload: ReplyRequest,
    request_id: str,
) -> ReviewReplyData:
    _require_permission(current)
    review = db.execute(
        text(
            "SELECT r.id, r.course_id, c.lecturer_id FROM course_reviews r"
            " JOIN courses c ON c.id = r.course_id WHERE r.id = :review_id FOR UPDATE"
        ),
        {"review_id": review_id},
    ).mappings().first()
    if review is None:
        raise AuthError(404, "NOT_FOUND", "Review not found")
    if str(review["lecturer_id"]) != current.user.id:
        raise AuthError(403, "FORBIDDEN", "Only the course lecturer may reply")
    reply = db.scalar(
        select(ReviewReply).where(ReviewReply.review_id == review_id).with_for_update()
    )
    current_version = 0 if reply is None else int(reply.version)
    if payload.version != current_version:
        raise AuthError(
            409,
            "VERSION_CONFLICT",
            "Review reply has been modified",
            data={"version": current_version},
        )
    if reply is None:
        reply = ReviewReply(
            review_id=review_id,
            lecturer_id=current.user.id,
            content=payload.content,
            version=0,
        )
        db.add(reply)
    else:
        reply.content = payload.content
        reply.version = current_version + 1
    try:
        db.flush()
        write_operation_log(
            db,
            operator_id=current.user.id,
            action="REVIEW_REPLY_SAVE",
            target_type="review",
            target_id=review_id,
            detail={"replyVersion": int(reply.version)},
            request_id=request_id,
        )
        db.commit()
    except DBAPIError as exc:
        db.rollback()
        original = getattr(exc, "orig", exc)
        args = tuple(getattr(original, "args", ()) or ())
        if args and args[0] == 1062 and "uk_review_replies_review" in str(original):
            raise AuthError(409, "VERSION_CONFLICT", "Review reply already exists") from exc
        raise
    return ReviewReplyData(
        content=reply.content,
        version=int(reply.version),
        repliedAt=iso_utc(reply.created_at) or "",
    )
