"""课程分类持久化模型（P0-04A，API 设计 §5.2、§7；数据库 `course_categories`）。

字段与 canonical SQL 完全一致：`name` 唯一（`uk_categories_name`）、`sort_order` 非负、
`version` 为乐观锁版本、启停由 `enabled` 表达。分类不提供删除接口，历史课程关联通过
`courses.category_id` 外键 RESTRICT 保留，本模块不定义任何级联关系。
"""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.security import utc_now
from app.db.base import Base


def _new_uuid() -> str:
    return str(uuid4())


class CourseCategory(Base):
    __tablename__ = "course_categories"
    __table_args__ = (
        UniqueConstraint("name", name="uk_categories_name"),
        Index("idx_categories_enabled_sort", "enabled", "sort_order", "name"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    sort_order: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="1")
    version: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default="0"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
        onupdate=utc_now,
        server_onupdate=func.now(),
    )
