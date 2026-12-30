"""课程统计列表 DTO（1222 核心闭环，API 设计 §12.3）。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.statistics import CourseRanking, StatisticsQuery


class CourseStatisticsQuery(StatisticsQuery):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    keyword: str | None = Field(default=None, max_length=100)
    sort: Literal[
        "learnerCount", "completedLearnerCount", "completedVideoCount", "averageRating"
    ] = "learnerCount"
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100, alias="pageSize")


class CourseStatisticsListData(BaseModel):
    items: list[CourseRanking]
    total: int
    page: int
    pageSize: int
    totalPages: int
