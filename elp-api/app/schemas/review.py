"""课程评价查询与提交契约模型（API 设计 §8.10）。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ReviewUser(BaseModel):
    id: str
    displayName: str


class ReviewReply(BaseModel):
    content: str
    repliedAt: str


class ReviewItem(BaseModel):
    id: str
    user: ReviewUser
    rating: int
    content: str
    reply: ReviewReply | None
    createdAt: str
    moderationStatus: Literal["VISIBLE", "HIDDEN"] = "VISIBLE"


class ReviewSummary(BaseModel):
    averageRating: float | None
    reviewCount: int
    ratingDistribution: dict[str, int]


class ReviewListData(BaseModel):
    summary: ReviewSummary
    myReview: ReviewItem | None
    items: list[ReviewItem]
    total: int
    page: int
    pageSize: int
    totalPages: int


class CreateReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rating: int = Field(ge=1, le=5)
    content: str = Field(min_length=1, max_length=500)

    @field_validator("content", mode="before")
    @classmethod
    def normalize_content(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class ReviewListQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rating: int | None = Field(default=None, ge=1, le=5)
    page: int = Field(default=1, ge=1)
    pageSize: int = Field(default=20, ge=1, le=100)
