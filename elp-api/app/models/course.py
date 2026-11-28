"""课程持久化模型（P0-04B，API 设计 §5.3、§9.3～§9.6；数据库 `courses`）。

字段与 canonical SQL 完全一致（`preparation/database/schema/01_create_tables.sql`），
本模块只做 ORM 映射，不新增、不删除、不重命名任何列：

- `status`/`sensitivity`/`cover_status` 在数据库中是 `ENUM`，这里按项目既有约定
  （见 `app/models/user.py` 的 `status`）映射为定长字符串，由服务层白名单校验取值；
- 外键、CHECK 约束和 52 个业务触发器只由 canonical SQL 与 Alembic 基线持有，
  ORM 不重复声明 `ForeignKey`：章节、视频、分类和审核记录的模型分属 P0-06A、P0-04A
  与 P0-09B，若在此声明跨表外键会让 `Base.metadata.create_all` 依赖尚未导入的表；
- `version` 是作者内容乐观锁，章节/视频变更由数据库触发器自动递增，Worker 回写的
  封面派生字段（`cover_status`/`cover_object_key`/`source_video_id`）不递增版本。
"""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import BigInteger, DateTime, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.security import utc_now
from app.db.base import Base

COURSE_STATUSES = ("DRAFT", "PENDING_REVIEW", "PUBLISHED", "REJECTED", "OFFLINE")
COURSE_SENSITIVITIES = ("NORMAL", "SENSITIVE")
COVER_STATUSES = ("PENDING", "READY", "PLACEHOLDER")

TITLE_MIN_LENGTH = 1
TITLE_MAX_LENGTH = 100
SUMMARY_MIN_LENGTH = 1
SUMMARY_MAX_LENGTH = 5000
REJECTION_REASON_MAX_LENGTH = 1000


def _new_uuid() -> str:
    return str(uuid4())


class Course(Base):
    __tablename__ = "courses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    lecturer_id: Mapped[str] = mapped_column(String(36), nullable=False)
    category_id: Mapped[str] = mapped_column(String(36), nullable=False)
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="DRAFT")
    sensitivity: Mapped[str] = mapped_column(String(16), nullable=False, default="NORMAL")
    approved_version: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    version: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    cover_status: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING")
    cover_object_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    source_video_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)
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
