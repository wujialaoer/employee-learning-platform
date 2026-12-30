"""讲师评论管理与全员多层/多条回复契约模型（1222 核心闭环）。"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.comment import CommentReply, CommentUser


class ManagementCommentItem(BaseModel):
    id: str
    course: dict[str, str]
    user: CommentUser
    rating: int | None = None
    content: str
    moderationStatus: Literal["VISIBLE", "HIDDEN"]
    version: int
    replies: list[CommentReply]
    createdAt: str


class ManagementCommentListData(BaseModel):
    items: list[ManagementCommentItem]
    total: int
    page: int
    pageSize: int
    totalPages: int


class ManagementCommentQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    courseId: str | None = None
    replied: bool | None = None
    createdFrom: datetime | None = None
    createdTo: datetime | None = None
    page: int = Field(default=1, ge=1)
    pageSize: int = Field(default=20, ge=1, le=100)


class CreateCommentReplyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=1000)

    @field_validator("content", mode="before")
    @classmethod
    def normalize_content(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value
