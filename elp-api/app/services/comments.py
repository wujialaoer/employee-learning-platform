"""课程无限评论与多条讲师回复查询。"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from sqlalchemy import bindparam, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.models.course import Course
from app.schemas.comment import (
    CommentItem,
    CommentListData,
    CommentListQuery,
    CommentReply,
    CommentUser,
    CreateCommentRequest,
)
from app.services.course_catalog import iso_utc, require_learn_permission
from app.services.permissions import permissions_for_roles
from app.services.session import AuthError, CurrentSession

_COMMENT_SELECT = """
SELECT c.id, c.user_id, u.display_name, c.content, c.moderation_status, c.created_at
  FROM course_comments c
  JOIN users u ON u.id = c.user_id
"""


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


def _reply_map(db: Session, comment_ids: list[str]) -> dict[str, list[CommentReply]]:
    if not comment_ids:
        return {}
    rows = db.execute(
        text(
            "SELECT c.id, c.parent_id, c.user_id, u.display_name, c.content, c.created_at"
            " FROM course_comments c JOIN users u ON u.id = c.user_id"
            " WHERE c.parent_id IN :ids AND c.moderation_status = 'VISIBLE'"
            " ORDER BY c.created_at ASC, c.id ASC"
        ).bindparams(bindparam("ids", expanding=True)),
        {"ids": comment_ids},
    ).mappings().all()
    result: dict[str, list[CommentReply]] = {comment_id: [] for comment_id in comment_ids}
    for row in rows:
        created_at = iso_utc(row["created_at"])
        assert created_at is not None
        result[str(row["parent_id"])].append(
            CommentReply(
                id=str(row["id"]),
                user=CommentUser(id=str(row["user_id"]), displayName=str(row["display_name"])),
                content=str(row["content"]),
                createdAt=created_at,
            )
        )
    return result


def _item(row: Any, replies: list[CommentReply]) -> CommentItem:
    created_at = iso_utc(row["created_at"])
    assert created_at is not None
    return CommentItem(
        id=str(row["id"]),
        user=CommentUser(id=str(row["user_id"]), displayName=str(row["display_name"])),
        content=str(row["content"]),
        replies=replies,
        createdAt=created_at,
        moderationStatus=str(row["moderation_status"]),
    )


def list_comments(
    db: Session, current: CurrentSession, course_id: str, query: CommentListQuery
) -> CommentListData:
    _published_course(db, current, course_id)
    where = (
        "c.course_id = :course_id AND c.parent_id IS NULL"
        " AND (c.moderation_status = 'VISIBLE' OR c.user_id = :user_id)"
    )
    params: dict[str, object] = {"course_id": course_id, "user_id": current.user.id}
    total = int(
        db.execute(
            text(f"SELECT COUNT(*) FROM course_comments c WHERE {where}"), params
        ).scalar_one()
    )
    rows = db.execute(
        text(
            f"{_COMMENT_SELECT} WHERE {where} ORDER BY c.created_at DESC, c.id DESC"
            " LIMIT :limit OFFSET :offset"
        ),
        {**params, "limit": query.pageSize, "offset": (query.page - 1) * query.pageSize},
    ).mappings().all()
    replies = _reply_map(db, [str(row["id"]) for row in rows])
    return CommentListData(
        items=[_item(row, replies[str(row["id"])]) for row in rows],
        total=total,
        page=query.page,
        pageSize=query.pageSize,
        totalPages=(total + query.pageSize - 1) // query.pageSize if total else 0,
    )


def create_comment(
    db: Session, current: CurrentSession, course_id: str, payload: CreateCommentRequest
) -> CommentItem:
    _published_course(db, current, course_id, for_update=True)
    permissions = permissions_for_roles(role.code for role in current.user.roles)
    if "review:create" not in permissions:
        raise AuthError(403, "FORBIDDEN", "Comment creation permission is required")
    comment_id = str(uuid4())
    try:
        db.execute(
            text(
                "INSERT INTO course_comments"
                " (id, course_id, user_id, parent_id, content, moderation_status,"
                "  moderation_version, version)"
                " VALUES (:id, :course_id, :user_id, NULL, :content, 'VISIBLE', 0, 0)"
            ),
            {
                "id": comment_id,
                "course_id": course_id,
                "user_id": current.user.id,
                "content": payload.content,
            },
        )
        db.commit()
    except DBAPIError:
        db.rollback()
        raise
    row = db.execute(
        text(f"{_COMMENT_SELECT} WHERE c.id = :id"), {"id": comment_id}
    ).mappings().one()
    return _item(row, [])
