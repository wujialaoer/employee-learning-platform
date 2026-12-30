"""课程无限评论与全员多层/多条回复契约模型（1222 核心闭环）。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CommentUser(BaseModel):
    id: str
    displayName: str


class CommentReply(BaseModel):
    id: str
    parentId: str
    user: CommentUser
    content: str
    isLecturerReply: bool = False
    replies: list[CommentReply] = Field(default_factory=list)
    createdAt: str


CommentReply.model_rebuild()


class CommentItem(BaseModel):
    id: str
    user: CommentUser
    rating: int | None = None
    content: str
    replies: list[CommentReply]
    createdAt: str
    moderationStatus: Literal["VISIBLE", "HIDDEN"] = "VISIBLE"


class CommentListData(BaseModel):
    items: list[CommentItem]
    total: int
    page: int
    pageSize: int
    totalPages: int


class CreateCommentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=500)

    @field_validator("content", mode="before")
    @classmethod
    def normalize_content(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class CommentListQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page: int = Field(default=1, ge=1)
    pageSize: int = Field(default=20, ge=1, le=100)
