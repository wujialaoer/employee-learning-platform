"""课程评论处置记录模型。"""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import CHAR, ForeignKey, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.security import utc_now
from app.db.base import Base


def _new_uuid() -> str:
    return str(uuid4())


class CourseCommentModerationRecord(Base):
    __tablename__ = "course_comment_moderation_records"

    id: Mapped[str] = mapped_column(CHAR(36), primary_key=True, default=_new_uuid)
    comment_id: Mapped[str] = mapped_column(
        CHAR(36),
        ForeignKey("course_comments.id", ondelete="RESTRICT", onupdate="RESTRICT"),
        nullable=False,
    )
    operator_id: Mapped[str] = mapped_column(
        CHAR(36),
        ForeignKey("users.id", ondelete="RESTRICT", onupdate="RESTRICT"),
        nullable=False,
    )
    action: Mapped[str] = mapped_column(String(16), nullable=False)
    reason: Mapped[str] = mapped_column(String(1000), nullable=False)
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        nullable=False,
        default=utc_now,
        server_default=text("CURRENT_TIMESTAMP(6)"),
    )
