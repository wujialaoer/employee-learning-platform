"""统计角色范围与 Asia/Shanghai 日期窗口。"""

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
    start: date
    end: date
    utc_from: datetime
    utc_to: datetime

    @property
    def previous(self) -> DateWindow:
        days = (self.end - self.start).days + 1
        end = self.start - timedelta(days=1)
        start = end - timedelta(days=days - 1)
        return window(start, end)


def resolve_scope(current: CurrentSession) -> StatisticsScope:
    permissions = permissions_for_roles(role.code for role in current.user.roles)
    if "stats:all" in permissions:
        return StatisticsScope(user_id=current.user.id, mode="ALL_COURSES")
    if "stats:own-courses" in permissions:
        return StatisticsScope(user_id=current.user.id, mode="OWN_COURSES")
    raise AuthError(403, "FORBIDDEN", "Statistics permission is required")


def shanghai_offset_minutes(reference: datetime | None = None) -> int:
    """Asia/Shanghai 相对 UTC 的偏移分钟数，供 SQL 按日分桶复用同一时区口径。"""
    moment = reference or datetime.now(UTC)
    offset = moment.astimezone(SHANGHAI).utcoffset() or timedelta(0)
    return int(offset.total_seconds() // 60)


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
    assert query.date_from is not None and query.date_to is not None
    return window(query.date_from, query.date_to)


def scoped_courses(scope: StatisticsScope, query: StatisticsQuery) -> tuple[str, dict[str, Any]]:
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
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    cte = (
        "WITH scoped_courses AS ("
        " SELECT c.id, c.title, c.lecturer_id, u.display_name AS lecturer_name"
        " FROM courses c JOIN users u ON u.id = c.lecturer_id"
        f"{where})"
    )
    return cte, params
