"""讲师本人课程评价管理与全员无限多层/多条相互回复（1222 核心闭环）。"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.schemas.comment import CommentReply, CommentUser
from app.schemas.course import naive_utc
from app.schemas.management_comment import (
    CreateCommentReplyRequest,
    ManagementCommentItem,
    ManagementCommentListData,
    ManagementCommentQuery,
)
from app.services.comments import build_reply_trees
from app.services.course_catalog import iso_utc, require_learn_permission
from app.services.media_cleanup import write_operation_log
from app.services.permissions import permissions_for_roles
from app.services.session import AuthError, CurrentSession

_SELECT = """
SELECT c.id, c.course_id, course.title AS course_title, course.lecturer_id,
       c.user_id, u.display_name, c.content, c.moderation_status, c.version,
       c.created_at, r.rating AS user_rating
  FROM course_comments c
  JOIN courses course ON course.id = c.course_id
  JOIN users u ON u.id = c.user_id
  LEFT JOIN course_ratings r ON r.course_id = c.course_id AND r.user_id = c.user_id
"""


def _require_management_permission(current: CurrentSession) -> None:
    permissions = permissions_for_roles(role.code for role in current.user.roles)
    if "course:reply:own" not in permissions:
        raise AuthError(403, "FORBIDDEN", "Comment reply management permission is required")


def _require_reply_permission(current: CurrentSession) -> None:
    permissions = permissions_for_roles(role.code for role in current.user.roles)
    if "review:create" not in permissions:
        raise AuthError(403, "FORBIDDEN", "Comment reply permission is required")


def _item(row: Any, replies: list[CommentReply]) -> ManagementCommentItem:
    created_at = iso_utc(row["created_at"])
    assert created_at is not None
    rating = row.get("user_rating")
    return ManagementCommentItem(
        id=str(row["id"]),
        course={"id": str(row["course_id"]), "title": str(row["course_title"])},
        user=CommentUser(id=str(row["user_id"]), displayName=str(row["display_name"])),
        rating=None if rating is None else int(rating),
        content=str(row["content"]),
        moderationStatus=str(row["moderation_status"]),
        version=int(row["version"]),
        replies=replies,
        createdAt=created_at,
    )


def list_management_comments(
    db: Session, current: CurrentSession, query: ManagementCommentQuery
) -> ManagementCommentListData:
    _require_management_permission(current)
    clauses = ["course.lecturer_id = :lecturer_id", "c.parent_id IS NULL"]
    params: dict[str, object] = {"lecturer_id": current.user.id}
    if query.courseId:
        clauses.append("c.course_id = :course_id")
        params["course_id"] = query.courseId
    if query.replied is True:
        clauses.append("EXISTS (SELECT 1 FROM course_comments reply WHERE reply.parent_id = c.id)")
    elif query.replied is False:
        clauses.append(
            "NOT EXISTS (SELECT 1 FROM course_comments reply WHERE reply.parent_id = c.id)"
        )
    if query.createdFrom is not None:
        clauses.append("c.created_at >= :created_from")
        params["created_from"] = naive_utc(query.createdFrom)
    if query.createdTo is not None:
        clauses.append("c.created_at <= :created_to")
        params["created_to"] = naive_utc(query.createdTo)
    where = " AND ".join(clauses)
    total = int(
        db.execute(
            text(
                "SELECT COUNT(*) FROM course_comments c"
                " JOIN courses course ON course.id = c.course_id WHERE " + where
            ),
            params,
        ).scalar_one()
    )
    rows = db.execute(
        text(
            f"{_SELECT} WHERE {where} ORDER BY c.created_at DESC, c.id DESC"
            " LIMIT :limit OFFSET :offset"
        ),
        {**params, "limit": query.pageSize, "offset": (query.page - 1) * query.pageSize},
    ).mappings().all()
    root_ids = [str(row["id"]) for row in rows]
    lecturer_by_root = {str(row["id"]): str(row["lecturer_id"]) for row in rows}
    replies = build_reply_trees(db, root_ids, lecturer_by_root)
    return ManagementCommentListData(
        items=[_item(row, replies[str(row["id"])]) for row in rows],
        total=total,
        page=query.page,
        pageSize=query.pageSize,
        totalPages=(total + query.pageSize - 1) // query.pageSize if total else 0,
    )


def _root_is_visible(db: Session, start_id: str) -> bool:
    """沿 parent_id 向上回溯至根评论，确保不能对已隐藏根评论下的节点继续公开回复。"""
    current_id: str | None = start_id
    for _ in range(128):
        if current_id is None:
            return False
        row = db.execute(
            text(
                "SELECT parent_id, moderation_status FROM course_comments WHERE id = :id"
            ),
            {"id": current_id},
        ).mappings().first()
        if row is None:
            return False
        if row["parent_id"] is None:
            return str(row["moderation_status"]) == "VISIBLE"
        current_id = str(row["parent_id"])
    return False


def create_comment_reply(
    db: Session,
    current: CurrentSession,
    comment_id: str,
    payload: CreateCommentReplyRequest,
    request_id: str,
) -> CommentReply:
    require_learn_permission(current)
    _require_reply_permission(current)
    # 1222 / D-073：允许回复根评论或任意层级的已有回复（不再限制 c.parent_id IS NULL）。
    target = db.execute(
        text(
            "SELECT c.id, c.course_id, course.lecturer_id FROM course_comments c"
            " JOIN courses course ON course.id = c.course_id"
            " WHERE c.id = :comment_id AND course.status = 'PUBLISHED' FOR UPDATE"
        ),
        {"comment_id": comment_id},
    ).mappings().first()
    if target is None or not _root_is_visible(db, comment_id):
        raise AuthError(404, "NOT_FOUND", "Comment not found")
    reply_id = str(uuid4())
    lecturer_id = str(target["lecturer_id"])
    try:
        db.execute(
            text(
                "INSERT INTO course_comments"
                " (id, course_id, user_id, parent_id, content, moderation_status,"
                "  moderation_version, version)"
                " VALUES (:id, :course_id, :user_id, :parent_id, :content, 'VISIBLE', 0, 0)"
            ),
            {
                "id": reply_id,
                "course_id": str(target["course_id"]),
                "user_id": current.user.id,
                "parent_id": comment_id,
                "content": payload.content,
            },
        )
        write_operation_log(
            db,
            operator_id=current.user.id,
            action="COMMENT_REPLY_CREATE",
            target_type="comment",
            target_id=comment_id,
            detail={"replyId": reply_id},
            request_id=request_id,
        )
        db.commit()
    except DBAPIError:
        db.rollback()
        raise
    row = db.execute(
        text(
            "SELECT c.id, c.parent_id, c.user_id, u.display_name, c.content, c.created_at"
            " FROM course_comments c JOIN users u ON u.id = c.user_id WHERE c.id = :id"
        ),
        {"id": reply_id},
    ).mappings().one()
    created_at = iso_utc(row["created_at"])
    assert created_at is not None
    return CommentReply(
        id=str(row["id"]),
        parentId=str(row["parent_id"]),
        user=CommentUser(id=str(row["user_id"]), displayName=str(row["display_name"])),
        content=str(row["content"]),
        isLecturerReply=(str(row["user_id"]) == lecturer_id),
        replies=[],
        createdAt=created_at,
    )
