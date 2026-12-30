"""管理员评价查询、隐藏/恢复与不可变处置记录（1222 核心闭环）。"""

from __future__ import annotations

from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.schemas.comment import CommentUser
from app.schemas.comment_moderation import (
    AdminCommentItem,
    AdminCommentListData,
    AdminCommentQuery,
    ModerationData,
    ModerationRequest,
)
from app.schemas.course import naive_utc
from app.services.comments import build_reply_trees
from app.services.course_catalog import iso_utc
from app.services.idempotency import (
    recover_concurrent_claim,
    replay,
    request_fingerprint,
    require_idempotency_key,
    store,
)
from app.services.media_cleanup import write_operation_log
from app.services.permissions import permissions_for_roles
from app.services.session import AuthError, CurrentSession


def _require_permission(current: CurrentSession) -> None:
    permissions = permissions_for_roles(role.code for role in current.user.roles)
    if "review:moderate" not in permissions:
        raise AuthError(403, "FORBIDDEN", "Comment moderation permission is required")


def list_admin_comments(
    db: Session, current: CurrentSession, query: AdminCommentQuery
) -> AdminCommentListData:
    _require_permission(current)
    clauses: list[str] = ["c.parent_id IS NULL"]
    params: dict[str, object] = {}
    if query.keyword:
        clauses.append(
            "(c.content LIKE :keyword ESCAPE '!'"
            " OR course.title LIKE :keyword ESCAPE '!'"
            " OR u.display_name LIKE :keyword ESCAPE '!')"
        )
        escaped = query.keyword.replace("!", "!!").replace("%", "!%").replace("_", "!_")
        params["keyword"] = f"%{escaped}%"
    if query.courseId:
        clauses.append("c.course_id = :course_id")
        params["course_id"] = query.courseId
    if query.moderationStatus is not None:
        clauses.append("c.moderation_status = :moderation_status")
        params["moderation_status"] = query.moderationStatus
    if query.createdFrom is not None:
        clauses.append("c.created_at >= :created_from")
        params["created_from"] = naive_utc(query.createdFrom)
    if query.createdTo is not None:
        clauses.append("c.created_at <= :created_to")
        params["created_to"] = naive_utc(query.createdTo)
    where = " WHERE " + " AND ".join(clauses)
    total = int(
        db.execute(
            text(
                "SELECT COUNT(*) FROM course_comments c"
                " JOIN courses course ON course.id = c.course_id"
                " JOIN users u ON u.id = c.user_id"
                + where
            ),
            params,
        ).scalar_one()
    )
    statement = (
        "SELECT c.id, c.course_id, course.title AS course_title, course.lecturer_id,"
        " c.user_id, u.display_name, c.content, c.moderation_status, c.moderation_version,"
        " c.version, c.created_at, r.rating AS user_rating"
        " FROM course_comments c JOIN courses course ON course.id = c.course_id"
        " JOIN users u ON u.id = c.user_id"
        " LEFT JOIN course_ratings r ON r.course_id = c.course_id AND r.user_id = c.user_id"
        + where
        + " ORDER BY c.created_at DESC, c.id DESC LIMIT :limit OFFSET :offset"
    )
    params["limit"] = query.pageSize
    params["offset"] = (query.page - 1) * query.pageSize
    rows = db.execute(text(statement), params).mappings().all()
    root_ids = [str(row["id"]) for row in rows]
    lecturer_by_root = {str(row["id"]): str(row["lecturer_id"]) for row in rows}
    replies = build_reply_trees(db, root_ids, lecturer_by_root)
    items: list[AdminCommentItem] = []
    for row in rows:
        created_at = iso_utc(row["created_at"])
        assert created_at is not None
        rating = row.get("user_rating")
        comment_id = str(row["id"])
        items.append(
            AdminCommentItem(
                id=comment_id,
                course={"id": str(row["course_id"]), "title": str(row["course_title"])},
                user=CommentUser(id=str(row["user_id"]), displayName=str(row["display_name"])),
                rating=None if rating is None else int(rating),
                content=str(row["content"]),
                replies=replies[comment_id],
                moderationStatus=str(row["moderation_status"]),
                moderationVersion=int(row["moderation_version"]),
                version=int(row["version"]),
                createdAt=created_at,
            )
        )
    return AdminCommentListData(
        items=items,
        total=total,
        page=query.page,
        pageSize=query.pageSize,
        totalPages=(total + query.pageSize - 1) // query.pageSize if total else 0,
    )


def moderate_comment(
    db: Session,
    current: CurrentSession,
    comment_id: str,
    payload: ModerationRequest,
    idempotency_key: str | None,
    request_id: str,
) -> ModerationData:
    _require_permission(current)
    key = require_idempotency_key(idempotency_key)
    comment = db.execute(
        text(
            "SELECT moderation_status, moderation_version FROM course_comments"
            " WHERE id = :comment_id AND parent_id IS NULL FOR UPDATE"
        ),
        {"comment_id": comment_id},
    ).mappings().first()
    if comment is None:
        raise AuthError(404, "NOT_FOUND", "Comment not found")
    path = f"/admin/comments/{comment_id}/moderation"
    fingerprint = request_fingerprint(
        {"action": payload.action, "reason": payload.reason, "version": payload.version}
    )
    replayed = replay(
        db, user_id=current.user.id, path=path, key=key, fingerprint=fingerprint
    )
    if replayed is not None:
        return ModerationData.model_validate(replayed["data"])
    current_version = int(comment["moderation_version"])
    if payload.version != current_version:
        raise AuthError(
            409,
            "VERSION_CONFLICT",
            "Comment moderation version conflict",
            data={"version": current_version},
        )
    current_status = str(comment["moderation_status"])
    expected_status = "VISIBLE" if payload.action == "HIDE" else "HIDDEN"
    if current_status != expected_status:
        raise AuthError(409, "INVALID_STATE_TRANSITION", "Invalid moderation transition")
    next_status = "HIDDEN" if payload.action == "HIDE" else "VISIBLE"
    next_version = current_version + 1
    try:
        db.execute(
            text(
                "UPDATE course_comments SET moderation_status = :status,"
                " moderation_version = :version WHERE id = :comment_id"
            ),
            {"status": next_status, "version": next_version, "comment_id": comment_id},
        )
        db.execute(
            text(
                "INSERT INTO course_comment_moderation_records"
                " (id, comment_id, operator_id, action, reason, request_id, created_at)"
                " VALUES (:id, :comment_id, :operator_id, :action, :reason, :request_id,"
                "         UTC_TIMESTAMP(6))"
            ),
            {
                "id": str(uuid4()),
                "comment_id": comment_id,
                "operator_id": current.user.id,
                "action": payload.action,
                "reason": payload.reason,
                "request_id": request_id,
            },
        )
        write_operation_log(
            db,
            operator_id=current.user.id,
            action="COMMENT_MODERATION",
            target_type="comment",
            target_id=comment_id,
            detail={"action": payload.action, "moderationVersion": next_version},
            request_id=request_id,
        )
        data = ModerationData(moderationStatus=next_status, moderationVersion=next_version)
        store(
            db,
            user_id=current.user.id,
            path=path,
            key=key,
            fingerprint=fingerprint,
            response_snapshot={"data": data.model_dump(mode="json"), "httpStatus": 200},
        )
        db.commit()
    except DBAPIError as exc:
        recovered = recover_concurrent_claim(
            db,
            exc,
            user_id=current.user.id,
            path=path,
            key=key,
            fingerprint=fingerprint,
        )
        return ModerationData.model_validate(recovered["data"])
    return data
