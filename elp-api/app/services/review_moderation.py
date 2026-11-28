"""管理员评价查询、隐藏/恢复与不可变处置记录。"""

from __future__ import annotations

from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.schemas.course import naive_utc
from app.schemas.review_moderation import (
    AdminReviewItem,
    AdminReviewListData,
    AdminReviewQuery,
    ModerationData,
    ModerationRequest,
)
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
        raise AuthError(403, "FORBIDDEN", "Review moderation permission is required")


def list_admin_reviews(
    db: Session, current: CurrentSession, query: AdminReviewQuery
) -> AdminReviewListData:
    _require_permission(current)
    clauses: list[str] = []
    params: dict[str, object] = {}
    if query.keyword:
        clauses.append("(r.content LIKE :keyword ESCAPE '!' OR c.title LIKE :keyword ESCAPE '!')")
        escaped = query.keyword.replace("!", "!!").replace("%", "!%").replace("_", "!_")
        params["keyword"] = f"%{escaped}%"
    if query.courseId:
        clauses.append("r.course_id = :course_id")
        params["course_id"] = query.courseId
    if query.rating is not None:
        clauses.append("r.rating = :rating")
        params["rating"] = query.rating
    if query.moderationStatus is not None:
        clauses.append("r.moderation_status = :moderation_status")
        params["moderation_status"] = query.moderationStatus
    if query.createdFrom is not None:
        clauses.append("r.created_at >= :created_from")
        params["created_from"] = naive_utc(query.createdFrom)
    if query.createdTo is not None:
        clauses.append("r.created_at <= :created_to")
        params["created_to"] = naive_utc(query.createdTo)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    total = int(
        db.execute(
            text(
                "SELECT COUNT(*) FROM course_reviews r JOIN courses c ON c.id = r.course_id"
                + where
            ),
            params,
        ).scalar_one()
    )
    statement = (
        "SELECT r.id, r.course_id, c.title AS course_title, r.user_id, u.display_name,"
        " r.rating, r.content, r.moderation_status, r.moderation_version, r.version,"
        " r.created_at FROM course_reviews r JOIN courses c ON c.id = r.course_id"
        " JOIN users u ON u.id = r.user_id"
        + where
        + " ORDER BY r.created_at DESC, r.id DESC LIMIT :limit OFFSET :offset"
    )
    params["limit"] = query.pageSize
    params["offset"] = (query.page - 1) * query.pageSize
    rows = db.execute(text(statement), params).mappings().all()
    items: list[AdminReviewItem] = []
    for row in rows:
        created_at = iso_utc(row["created_at"])
        assert created_at is not None
        items.append(
            AdminReviewItem(
                id=str(row["id"]),
                course={"id": str(row["course_id"]), "title": str(row["course_title"])},
                user={"id": str(row["user_id"]), "displayName": str(row["display_name"])},
                rating=int(row["rating"]),
                content=str(row["content"]),
                moderationStatus=str(row["moderation_status"]),
                moderationVersion=int(row["moderation_version"]),
                version=int(row["version"]),
                createdAt=created_at,
            )
        )
    return AdminReviewListData(
        items=items,
        total=total,
        page=query.page,
        pageSize=query.pageSize,
        totalPages=(total + query.pageSize - 1) // query.pageSize if total else 0,
    )


def moderate_review(
    db: Session,
    current: CurrentSession,
    review_id: str,
    payload: ModerationRequest,
    idempotency_key: str | None,
    request_id: str,
) -> ModerationData:
    _require_permission(current)
    key = require_idempotency_key(idempotency_key)
    review = db.execute(
        text(
            "SELECT moderation_status, moderation_version FROM course_reviews"
            " WHERE id = :review_id FOR UPDATE"
        ),
        {"review_id": review_id},
    ).mappings().first()
    if review is None:
        raise AuthError(404, "NOT_FOUND", "Review not found")
    path = f"/admin/reviews/{review_id}/moderation"
    fingerprint = request_fingerprint(
        {"action": payload.action, "reason": payload.reason, "version": payload.version}
    )
    replayed = replay(
        db, user_id=current.user.id, path=path, key=key, fingerprint=fingerprint
    )
    if replayed is not None:
        return ModerationData.model_validate(replayed["data"])
    current_version = int(review["moderation_version"])
    if payload.version != current_version:
        raise AuthError(
            409,
            "VERSION_CONFLICT",
            "Review moderation version conflict",
            data={"version": current_version},
        )
    current_status = str(review["moderation_status"])
    expected_status = "VISIBLE" if payload.action == "HIDE" else "HIDDEN"
    if current_status != expected_status:
        raise AuthError(409, "INVALID_STATE_TRANSITION", "Invalid moderation transition")
    next_status = "HIDDEN" if payload.action == "HIDE" else "VISIBLE"
    next_version = current_version + 1
    try:
        db.execute(
            text(
                "UPDATE course_reviews SET moderation_status = :status,"
                " moderation_version = :version WHERE id = :review_id"
            ),
            {"status": next_status, "version": next_version, "review_id": review_id},
        )
        db.execute(
            text(
                "INSERT INTO review_moderation_records"
                " (id, review_id, operator_id, action, reason, request_id, created_at)"
                " VALUES (:id, :review_id, :operator_id, :action, :reason, :request_id,"
                "         UTC_TIMESTAMP(6))"
            ),
            {
                "id": str(uuid4()),
                "review_id": review_id,
                "operator_id": current.user.id,
                "action": payload.action,
                "reason": payload.reason,
                "request_id": request_id,
            },
        )
        write_operation_log(
            db,
            operator_id=current.user.id,
            action="REVIEW_MODERATION",
            target_type="review",
            target_id=review_id,
            detail={"action": payload.action, "moderationVersion": next_version},
            request_id=request_id,
        )
        data = ModerationData(
            moderationStatus=next_status, moderationVersion=next_version
        )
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
