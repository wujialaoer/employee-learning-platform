"""P0-04A 分类服务（API 设计 §3.1、§5.2、§7）。

职责边界：
- 授权只复用 P0-03A 的 ``permissions_for_roles`` 权限并集，要求 ``category:manage``；
- 列表一次查询分类、一次分组聚合 ``courses`` 关联数量，避免按分类逐条统计的 N+1；
- 写操作在事务内锁定分类行后比较乐观锁 ``version``，冲突返回 ``409 VERSION_CONFLICT``
  并在 ``data`` 中给出最新 ``version``，与 P0-03A 个人资料口径一致；
- 名称唯一由数据库 ``uk_categories_name`` 最终保证，服务层预检查与 IntegrityError 转换
  返回 ``400 VALIDATION_ERROR``，不新增错误码；
- 不提供删除路径；课程历史关联通过外键 RESTRICT 保留，停用只影响新的可选性。

``courseCount`` 口径：学员端列表只聚合 ``PUBLISHED`` 课程数，管理端聚合全部课程数，
避免向已登录但无 ``category:manage`` 的用户泄露未发布内容数量。
"""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import String, column, func, select, table
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import as_api_datetime, utc_now
from app.models.category import CourseCategory
from app.schemas.category import (
    CATEGORY_NAME_MAX_LENGTH,
    CATEGORY_NAME_MIN_LENGTH,
    CategoryData,
    CreateCategoryRequest,
    UpdateCategoryRequest,
)
from app.services.permissions import permissions_for_roles
from app.services.session import AuthError, CurrentSession

# P0-04B 之前的只读轻量引用：仅用于聚合计数，不引入课程 ORM，避免与课程模块文件耦合。
_courses_ref = table(
    "courses",
    column("category_id", String(36)),
    column("status", String(32)),
)


def require_category_manage(current: CurrentSession) -> None:
    """Reject authenticated users whose role-permission union lacks ``category:manage``."""
    role_codes: Sequence[str] = [role.code for role in current.user.roles]
    if "category:manage" not in permissions_for_roles(role_codes):
        raise AuthError(
            403,
            "FORBIDDEN",
            "Missing required permission: category:manage",
        )


def category_data(row: CourseCategory, course_count: int) -> CategoryData:
    """Serialize one row of the §5.2 category model with the aggregated course count."""
    return CategoryData(
        id=row.id,
        name=row.name,
        sortOrder=int(row.sort_order),
        enabled=bool(row.enabled),
        courseCount=course_count,
        version=int(row.version),
        createdAt=as_api_datetime(row.created_at),
    )


def _course_counts(db: Session, *, published_only: bool) -> dict[str, int]:
    """One grouped aggregate over ``courses`` so listing categories never issues per-row queries."""
    stmt = (
        select(_courses_ref.c.category_id, func.count())
        .group_by(_courses_ref.c.category_id)
    )
    if published_only:
        stmt = stmt.where(_courses_ref.c.status == "PUBLISHED")
    return {str(category_id): int(count) for category_id, count in db.execute(stmt)}


def list_categories(db: Session, *, enabled_only: bool) -> list[CategoryData]:
    """Return categories ordered by ``sortOrder`` then ``name`` with aggregated course counts."""
    stmt = select(CourseCategory).order_by(
        CourseCategory.sort_order.asc(),
        CourseCategory.name.asc(),
        CourseCategory.id.asc(),
    )
    if enabled_only:
        stmt = stmt.where(CourseCategory.enabled.is_(True))
    rows = list(db.scalars(stmt))
    counts = _course_counts(db, published_only=enabled_only)
    return [category_data(row, counts.get(row.id, 0)) for row in rows]


def _normalize_name(value: str) -> str:
    normalized = value.strip()
    if not CATEGORY_NAME_MIN_LENGTH <= len(normalized) <= CATEGORY_NAME_MAX_LENGTH:
        raise _name_validation_error(
            f"Category name must be between {CATEGORY_NAME_MIN_LENGTH} "
            f"and {CATEGORY_NAME_MAX_LENGTH} characters"
        )
    return normalized


def _name_validation_error(message: str) -> AuthError:
    return AuthError(
        400,
        "VALIDATION_ERROR",
        "Request validation failed",
        errors=(("name", message),),
    )


def _duplicate_name_error() -> AuthError:
    return _name_validation_error("Category name already exists")


def _ensure_name_available(db: Session, name: str, *, exclude_id: str | None = None) -> None:
    stmt = select(CourseCategory.id)
    if exclude_id is None:
        stmt = stmt.where(CourseCategory.name == name)
    else:
        stmt = stmt.where(CourseCategory.name == name, CourseCategory.id != exclude_id)
    if db.scalar(stmt.limit(1)) is not None:
        raise _duplicate_name_error()


def create_category(db: Session, payload: CreateCategoryRequest) -> CategoryData:
    """Insert a new category starting at ``version=0`` (§7.2: create never carries a version)."""
    name = _normalize_name(payload.name)
    sort_order = _validated_sort_order(payload.sortOrder)
    _ensure_name_available(db, name)
    row = CourseCategory(
        name=name,
        sort_order=sort_order,
        enabled=payload.enabled,
        version=0,
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        _reraise_duplicate_or_propagate(exc)
    db.refresh(row)
    return category_data(row, _course_counts(db, published_only=False).get(row.id, 0))


def update_category(db: Session, category_id: str, payload: UpdateCategoryRequest) -> CategoryData:
    """Apply a version-checked partial update: rename, reorder, enable or disable."""
    row = _lock_category(db, category_id)
    if row.version != payload.version:
        raise _version_conflict(row)

    name: str | None = None
    if payload.name is not None:
        name = _normalize_name(payload.name)
        if name != row.name:
            _ensure_name_available(db, name, exclude_id=row.id)
    sort_order = (
        _validated_sort_order(payload.sortOrder) if payload.sortOrder is not None else None
    )

    changed = False
    if name is not None and name != row.name:
        row.name = name
        changed = True
    if sort_order is not None and sort_order != int(row.sort_order):
        row.sort_order = sort_order
        changed = True
    if payload.enabled is not None and bool(payload.enabled) != bool(row.enabled):
        row.enabled = payload.enabled
        changed = True

    if changed:
        row.version += 1
        row.updated_at = utc_now()
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            _reraise_duplicate_or_propagate(exc)
        db.refresh(row)
    else:
        db.commit()

    counts = _course_counts(db, published_only=False)
    return category_data(row, counts.get(row.id, 0))


def _lock_category(db: Session, category_id: str) -> CourseCategory:
    row = db.scalar(
        select(CourseCategory).where(CourseCategory.id == category_id).with_for_update()
    )
    if row is None:
        raise AuthError(404, "NOT_FOUND", "Category not found")
    return row


def _version_conflict(row: CourseCategory) -> AuthError:
    return AuthError(
        409,
        "VERSION_CONFLICT",
        "Category has been modified",
        data={"version": int(row.version)},
    )


def _validated_sort_order(value: int) -> int:
    if value < 0:
        raise AuthError(
            400,
            "VALIDATION_ERROR",
            "Request validation failed",
            errors=(("sortOrder", "sortOrder must be a non-negative integer"),),
        )
    return int(value)


def _reraise_duplicate_or_propagate(exc: IntegrityError) -> None:
    if _is_duplicate_name_error(exc):
        raise _duplicate_name_error() from exc
    raise exc


def _is_duplicate_name_error(exc: IntegrityError) -> bool:
    args = getattr(exc.orig, "args", ())
    if not args:
        return False
    message = str(args[-1])
    if "uk_categories_name" in message:
        return True
    return str(args[0]) == "1062" and "course_categories" in message
