"""讲师评价查询与回复契约模型（API 设计 §10.2）。"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ReviewReplyData(BaseModel):
    content: str
    version: int
    repliedAt: str


class ManagementReviewItem(BaseModel):
    id: str
    course: dict[str, str]
    user: dict[str, str]
    rating: int
    content: str
    moderationStatus: Literal["VISIBLE", "HIDDEN"]
    version: int
    reply: ReviewReplyData | None
    createdAt: str


class ManagementReviewListData(BaseModel):
    items: list[ManagementReviewItem]
    total: int
    page: int
    pageSize: int
    totalPages: int


class ManagementReviewQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    courseId: str | None = None
    rating: int | None = Field(default=None, ge=1, le=5)
    replied: bool | None = None
    createdFrom: datetime | None = None
    createdTo: datetime | None = None
    page: int = Field(default=1, ge=1)
    pageSize: int = Field(default=20, ge=1, le=100)


class ReplyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=1000)
    version: int = Field(ge=0)

    @field_validator("content", mode="before")
    @classmethod
    def normalize_content(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value
