"""课程独立评分模型。"""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import CHAR, ForeignKey, Integer, text
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import Mapped, mapped_column

from app.core.security import utc_now
from app.db.base import Base


def _new_uuid() -> str:
    return str(uuid4())


class CourseRating(Base):
    __tablename__ = "course_ratings"

    id: Mapped[str] = mapped_column(CHAR(36), primary_key=True, default=_new_uuid)
    course_id: Mapped[str] = mapped_column(
        CHAR(36),
        ForeignKey("courses.id", ondelete="RESTRICT", onupdate="RESTRICT"),
        nullable=False,
    )
    user_id: Mapped[str] = mapped_column(
        CHAR(36),
        ForeignKey("users.id", ondelete="RESTRICT", onupdate="RESTRICT"),
        nullable=False,
    )
    rating: Mapped[int] = mapped_column(
        Integer().with_variant(mysql.TINYINT(unsigned=True), "mysql"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        nullable=False,
        default=utc_now,
        server_default=text("CURRENT_TIMESTAMP(6)"),
    )
