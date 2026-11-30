"""课程评论与讲师回复模型。"""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import CHAR, BigInteger, ForeignKey, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.security import utc_now
from app.db.base import Base


def _new_uuid() -> str:
    return str(uuid4())


class CourseComment(Base):
    __tablename__ = "course_comments"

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
    parent_id: Mapped[str | None] = mapped_column(
        CHAR(36),
        ForeignKey("course_comments.id", ondelete="RESTRICT", onupdate="RESTRICT"),
        nullable=True,
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    moderation_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="VISIBLE", server_default=text("'VISIBLE'")
    )
    moderation_version: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    version: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        nullable=False,
        default=utc_now,
        server_default=text("CURRENT_TIMESTAMP(6)"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        nullable=False,
        default=utc_now,
        server_default=text("CURRENT_TIMESTAMP(6)"),
        server_onupdate=text("CURRENT_TIMESTAMP(6)"),
    )
