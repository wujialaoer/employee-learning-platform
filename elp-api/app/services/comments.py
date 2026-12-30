"""课程无限评论与全员无限多层回复树查询（1222 核心闭环）。"""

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
SELECT c.id, c.course_id, c.user_id, u.display_name, c.content,
       c.moderation_status, c.created_at,
       r.rating AS user_rating
  FROM course_comments c
  JOIN users u ON u.id = c.user_id
  LEFT JOIN course_ratings r ON r.course_id = c.course_id AND r.user_id = c.user_id
"""


def _published_course(
    db: Session, current: CurrentSession, course_id: str, *, for_update: bool = False
) -> Course:
    require_learn_permission(current)
    statement = select(Course).where(Course.id == course_id)
    if for_update:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    course = db.scalar(statement)
    if course is None or course.status != "PUBLISHED":
        raise AuthError(404, "COURSE_NOT_FOUND", "Course not found")
    return course


def build_reply_trees(
    db: Session,
    root_ids: list[str],
    lecturer_by_root: dict[str, str],
) -> dict[str, list[CommentReply]]:
    """使用递归 CTE 一次拉取全部根评论的多层回复，并组装为嵌套树结构。"""
    if not root_ids:
        return {}
    rows = db.execute(
        text(
            """
            WITH RECURSIVE thread AS (
              SELECT c.id, c.parent_id, c.id AS root_id, c.course_id, c.user_id,
                     c.content, c.created_at, 0 AS depth
                FROM course_comments c
               WHERE c.id IN :root_ids
              UNION ALL
              SELECT child.id, child.parent_id, t.root_id, child.course_id, child.user_id,
                     child.content, child.created_at, t.depth + 1
                FROM course_comments child
                JOIN thread t ON child.parent_id = t.id
               WHERE t.depth < 64
            )
            SELECT t.id, t.parent_id, t.root_id, t.user_id, u.display_name,
                   t.content, t.created_at
              FROM thread t
              JOIN users u ON u.id = t.user_id
             WHERE t.depth > 0
             ORDER BY t.depth ASC, t.created_at ASC, t.id ASC
            """
        ).bindparams(bindparam("root_ids", expanding=True)),
        {"root_ids": root_ids},
    ).mappings().all()

    roots: dict[str, list[CommentReply]] = {root_id: [] for root_id in root_ids}
    nodes: dict[str, CommentReply] = {}
    for row in rows:
        reply_id = str(row["id"])
        parent_id = str(row["parent_id"])
        root_id = str(row["root_id"])
        user_id = str(row["user_id"])
        created_at = iso_utc(row["created_at"])
        assert created_at is not None
        node = CommentReply(
            id=reply_id,
            parentId=parent_id,
            user=CommentUser(id=user_id, displayName=str(row["display_name"])),
            content=str(row["content"]),
            isLecturerReply=(user_id == lecturer_by_root.get(root_id)),
            replies=[],
            createdAt=created_at,
        )
        nodes[reply_id] = node
        if parent_id in roots:
            roots[parent_id].append(node)
        elif parent_id in nodes:
            nodes[parent_id].replies.append(node)
    return roots


def _item(row: Any, replies: list[CommentReply]) -> CommentItem:
    created_at = iso_utc(row["created_at"])
    assert created_at is not None
    rating = row.get("user_rating")
    return CommentItem(
        id=str(row["id"]),
        user=CommentUser(id=str(row["user_id"]), displayName=str(row["display_name"])),
        rating=None if rating is None else int(rating),
        content=str(row["content"]),
        replies=replies,
        createdAt=created_at,
        moderationStatus=str(row["moderation_status"]),
    )


def list_comments(
    db: Session, current: CurrentSession, course_id: str, query: CommentListQuery
) -> CommentListData:
    course = _published_course(db, current, course_id)
    # 1222 核心口径：隐藏评价仅管理端可见，不进入公开列表（其下回复一并隐藏）。
    where = (
        "c.course_id = :course_id AND c.parent_id IS NULL AND c.moderation_status = 'VISIBLE'"
    )
    params: dict[str, object] = {"course_id": course_id}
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
    root_ids = [str(row["id"]) for row in rows]
    replies = build_reply_trees(
        db,
        root_ids,
        {root_id: course.lecturer_id for root_id in root_ids},
    )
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
