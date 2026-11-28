"""我的学习列表与最近学习查询。"""

from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core import security
from app.core.config import get_settings
from app.schemas.learning_dashboard import (
    LearningAction,
    LearningAssistData,
    LearningCoverData,
    LearningTab,
    MyLearningItem,
    MyLearningListData,
    MyLearningQuery,
)
from app.services.course_catalog import iso_utc, require_learn_permission
from app.services.cover_tokens import signed_cover_url
from app.services.session import CurrentSession

_SELECT = """
SELECT ml.course_id, ml.course_title, c.cover_status, c.cover_object_key,
       c.lecturer_id, ml.lecturer_name, c.category_id, cat.name AS category_name,
       c.sensitivity, c.version AS course_version, c.source_video_id,
       ml.status, ml.completed_video_count, ml.valid_video_count,
       COALESCE(ml.last_learned_at, ml.started_at) AS last_learned_at,
       COALESCE(
         (SELECT v.id FROM course_chapters ch JOIN videos v ON v.chapter_id = ch.id
           LEFT JOIN video_progress vp ON vp.user_id = :user_id
            AND vp.course_id = ml.course_id AND vp.video_id = v.id
          WHERE ch.course_id = ml.course_id AND ch.enabled = 1 AND v.enabled = 1
            AND v.status = 'READY' AND (vp.id IS NULL OR vp.status <> 'COMPLETED')
          ORDER BY ch.sort_order, v.sort_order, v.id LIMIT 1),
         (SELECT v.id FROM course_chapters ch JOIN videos v ON v.chapter_id = ch.id
           WHERE ch.course_id = ml.course_id AND ch.enabled = 1 AND v.enabled = 1
             AND v.status = 'READY'
           ORDER BY ch.sort_order, v.sort_order, v.id LIMIT 1)
       ) AS next_video_id,
       (SELECT lac.status FROM learning_assist_contents lac
         WHERE lac.course_id = ml.course_id) AS assist_status
  FROM v_my_learning ml
  JOIN courses c ON c.id = ml.course_id
  JOIN course_categories cat ON cat.id = c.category_id
 WHERE ml.user_id = :user_id AND c.status = 'PUBLISHED'
"""

_ALLOWED_ASSIST = {"PENDING", "PROCESSING", "READY", "EMPTY", "FAILED"}


def _assist(sensitivity: str, stored: object) -> LearningAssistData:
    if sensitivity == "SENSITIVE":
        return LearningAssistData(status="DISABLED")
    status = str(stored) if stored is not None else "PENDING"
    return LearningAssistData(status=status if status in _ALLOWED_ASSIST else "PENDING")


def _cover(
    status: str,
    *,
    course_id: str,
    object_key: str | None,
    source_video_id: str | None,
    course_version: int,
) -> LearningCoverData:
    return LearningCoverData(
        status=status,
        url=signed_cover_url(
            status=status,
            course_id=course_id,
            object_key=object_key,
            source_video_id=source_video_id,
            course_version=course_version,
            secret=security.auth_key(get_settings().auth_signing_secret),
        ),
    )


def _item(row: Any) -> MyLearningItem:
    status = str(row["status"])
    action: LearningAction = "REVIEW" if status == "COMPLETED" else "CONTINUE"
    last_learned_at = iso_utc(row["last_learned_at"])
    assert last_learned_at is not None
    return MyLearningItem(
        courseId=str(row["course_id"]),
        courseTitle=str(row["course_title"]),
        cover=_cover(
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
        lecturer={"id": str(row["lecturer_id"]), "displayName": str(row["lecturer_name"])},
        category={"id": str(row["category_id"]), "name": str(row["category_name"])},
        sensitivity=str(row["sensitivity"]),
        status=status,
        completedVideoCount=int(row["completed_video_count"] or 0),
        totalVideoCount=int(row["valid_video_count"] or 0),
        lastLearnedAt=last_learned_at,
        nextVideoId=None if row["next_video_id"] is None else str(row["next_video_id"]),
        action=action,
        learningAssist=_assist(str(row["sensitivity"]), row["assist_status"]),
    )


def _where(
    *,
    tab: LearningTab | None,
    keyword: str | None,
    category_id: str | None,
) -> tuple[str, dict[str, object]]:
    clauses: list[str] = []
    params: dict[str, object] = {}
    if tab == "learning":
        clauses.append("ml.status <> 'COMPLETED'")
    elif tab == "completed":
        clauses.append("ml.status = 'COMPLETED'")
    if keyword:
        clauses.append("ml.course_title LIKE :keyword ESCAPE '!'")
        params["keyword"] = f"%{keyword.replace('!', '!!').replace('%', '!%').replace('_', '!_')}%"
    if category_id:
        clauses.append("c.category_id = :category_id")
        params["category_id"] = category_id
    return (" AND " + " AND ".join(clauses) if clauses else ""), params


def list_my_learning(
    db: Session, current: CurrentSession, query: MyLearningQuery
) -> MyLearningListData:
    require_learn_permission(current)
    where, params = _where(
        tab=query.tab,
        keyword=query.keyword,
        category_id=query.categoryId,
    )
    params["user_id"] = current.user.id
    total = int(
        db.execute(
            text(
                "SELECT COUNT(*) FROM v_my_learning ml JOIN courses c ON c.id = ml.course_id"
                f" WHERE ml.user_id = :user_id AND c.status = 'PUBLISHED'{where}"
            ),
            params,
        ).scalar_one()
    )
    statement = (
        f"{_SELECT}{where} ORDER BY COALESCE(ml.last_learned_at, ml.started_at) DESC,"
        " ml.course_id DESC LIMIT :limit OFFSET :offset"
    )
    params["limit"] = query.pageSize
    params["offset"] = (query.page - 1) * query.pageSize
    rows = db.execute(text(statement), params).mappings().all()
    return MyLearningListData(
        items=[_item(row) for row in rows],
        total=total,
        page=query.page,
        pageSize=query.pageSize,
        totalPages=(total + query.pageSize - 1) // query.pageSize if total else 0,
    )


def recent_my_learning(
    db: Session, current: CurrentSession, limit: int = 5
) -> list[MyLearningItem]:
    require_learn_permission(current)
    statement = (
        f"{_SELECT} ORDER BY COALESCE(ml.last_learned_at, ml.started_at) DESC,"
        " ml.course_id DESC LIMIT :limit"
    )
    rows = (
        db.execute(text(statement), {"user_id": current.user.id, "limit": limit})
        .mappings()
        .all()
    )
    return [_item(row) for row in rows]


def continue_learning_item(db: Session, current: CurrentSession) -> MyLearningItem | None:
    require_learn_permission(current)
    statement = (
        f"{_SELECT} ORDER BY (ml.status = 'COMPLETED') ASC,"
        " COALESCE(ml.last_learned_at, ml.started_at) DESC, ml.course_id DESC LIMIT 1"
    )
    row = db.execute(text(statement), {"user_id": current.user.id}).mappings().first()
    return None if row is None else _item(row)


def next_video_details(
    db: Session, user_id: str, course_id: str, video_id: str
) -> tuple[str, int] | None:
    row = db.execute(
        text(
            "SELECT v.title, COALESCE(vp.position_sec, 0) FROM videos v"
            " JOIN course_chapters ch ON ch.id = v.chapter_id"
            " LEFT JOIN video_progress vp ON vp.user_id = :user_id"
            "  AND vp.course_id = :course_id AND vp.video_id = v.id"
            " WHERE v.id = :video_id AND ch.course_id = :course_id"
        ),
        {"user_id": user_id, "course_id": course_id, "video_id": video_id},
    ).first()
    return None if row is None else (str(row[0]), int(row[1]))
