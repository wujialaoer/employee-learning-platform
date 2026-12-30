"""统计角色范围与 Asia/Shanghai 日期窗口（1222 核心闭环）。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from app.schemas.statistics import StatisticsQuery
from app.services.permissions import permissions_for_roles
from app.services.session import AuthError, CurrentSession

SHANGHAI = ZoneInfo("Asia/Shanghai")


@dataclass(frozen=True)
class StatisticsScope:
    user_id: str
    mode: str


@dataclass(frozen=True)
class DateWindow:
    start: date | None
    end: date | None
    utc_from: datetime | None
    utc_to: datetime | None


def resolve_scope(current: CurrentSession) -> StatisticsScope:
    permissions = permissions_for_roles(role.code for role in current.user.roles)
    if "stats:all" in permissions:
        return StatisticsScope(user_id=current.user.id, mode="ALL_COURSES")
    if "stats:own-courses" in permissions:
        return StatisticsScope(user_id=current.user.id, mode="OWN_COURSES")
    raise AuthError(403, "FORBIDDEN", "Statistics permission is required")


def window(start: date, end: date) -> DateWindow:
    return DateWindow(
        start=start,
        end=end,
        utc_from=datetime.combine(start, time.min, SHANGHAI).astimezone(UTC).replace(tzinfo=None),
        utc_to=datetime.combine(end + timedelta(days=1), time.min, SHANGHAI)
        .astimezone(UTC)
        .replace(tzinfo=None),
    )


def query_window(query: StatisticsQuery) -> DateWindow:
    if query.date_from is None or query.date_to is None:
        return DateWindow(start=None, end=None, utc_from=None, utc_to=None)
    return window(query.date_from, query.date_to)


def escape_like(value: str) -> str:
    return value.replace("!", "!!").replace("%", "!%").replace("_", "!_")


def scoped_courses(
    scope: StatisticsScope,
    query: StatisticsQuery,
    *,
    keyword: str | None = None,
) -> tuple[str, dict[str, Any]]:
    clauses: list[str] = []
    params: dict[str, Any] = {}
    if scope.mode == "OWN_COURSES":
        clauses.append("c.lecturer_id = :scope_lecturer_id")
        params["scope_lecturer_id"] = scope.user_id
    elif query.lecturer_id:
        clauses.append("c.lecturer_id = :filter_lecturer_id")
        params["filter_lecturer_id"] = query.lecturer_id
    if query.course_id:
        clauses.append("c.id = :filter_course_id")
        params["filter_course_id"] = query.course_id
    if query.category_id:
        clauses.append("c.category_id = :filter_category_id")
        params["filter_category_id"] = query.category_id
    if keyword is not None:
        stripped = keyword.strip()
        if stripped:
            clauses.append("c.title LIKE :keyword ESCAPE '!'")
            params["keyword"] = f"%{escape_like(stripped)}%"
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    cte = (
        "WITH scoped_courses AS ("
        " SELECT c.id, c.title, c.status, c.category_id, cat.name AS category_name,"
        "        c.lecturer_id, u.display_name AS lecturer_name"
        " FROM courses c"
        " JOIN users u ON u.id = c.lecturer_id"
        " JOIN course_categories cat ON cat.id = c.category_id"
        f"{where})"
    )
    return cte, params
