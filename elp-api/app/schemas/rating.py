"""课程独立评分契约模型。"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class RatingSummary(BaseModel):
    averageRating: float | None
    ratingCount: int
    ratingDistribution: dict[str, int]


class RatingData(BaseModel):
    summary: RatingSummary
    myRating: int | None


class SaveRatingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rating: int = Field(ge=1, le=10)
