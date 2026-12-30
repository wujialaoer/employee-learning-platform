"""管理员评价处置契约模型（1222 核心闭环）。"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.comment import CommentReply, CommentUser


class AdminCommentItem(BaseModel):
    id: str
    course: dict[str, str]
    user: CommentUser
    rating: int | None = None
    content: str
    replies: list[CommentReply] = Field(default_factory=list)
    moderationStatus: Literal["VISIBLE", "HIDDEN"]
    moderationVersion: int
    version: int
    createdAt: str


class AdminCommentListData(BaseModel):
    items: list[AdminCommentItem]
    total: int
    page: int
    pageSize: int
    totalPages: int


class AdminCommentQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    keyword: str | None = Field(default=None, max_length=100)
    courseId: str | None = None
    moderationStatus: Literal["VISIBLE", "HIDDEN"] | None = None
    createdFrom: datetime | None = None
    createdTo: datetime | None = None
    page: int = Field(default=1, ge=1)
    pageSize: int = Field(default=20, ge=1, le=100)


class ModerationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["HIDE", "RESTORE"]
    reason: str = Field(min_length=1, max_length=1000)
    version: int = Field(ge=0)

    @field_validator("reason", mode="before")
    @classmethod
    def normalize_reason(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class ModerationData(BaseModel):
    moderationStatus: Literal["VISIBLE", "HIDDEN"]
    moderationVersion: int
