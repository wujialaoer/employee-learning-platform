"""课程统计列表、单课程与学员明细 DTO。"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.statistics import (
    CourseRanking,
    LearningStatusDistribution,
    LecturerRef,
    Metrics,
    StatisticsQuery,
    TrendItem,
)


class CourseStatisticsQuery(StatisticsQuery):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    keyword: str | None = Field(default=None, max_length=100)
    sort: Literal[
        "learnerCount", "completedLearnerCount", "completedVideoCount", "averageRating"
    ] = "learnerCount"
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100, alias="pageSize")


class LearnerStatisticsQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    keyword: str | None = Field(default=None, max_length=100)
    status: Literal["NOT_STARTED", "IN_PROGRESS", "COMPLETED"] | None = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100, alias="pageSize")


class CourseStatisticsListData(BaseModel):
    items: list[CourseRanking]
    total: int
    page: int
    pageSize: int
    totalPages: int


class CourseStatisticsDetailData(BaseModel):
    course: CourseIdentity
    metrics: Metrics
    trends: list[TrendItem]
    videoStatusDistribution: LearningStatusDistribution
    learnerStatusDistribution: LearningStatusDistribution


class CourseIdentity(BaseModel):
    id: str
    title: str
    lecturer: LecturerRef


class LearnerStatisticsItem(BaseModel):
    learner: LecturerRef
    status: Literal["NOT_STARTED", "IN_PROGRESS", "COMPLETED"]
    completedVideoCount: int
    totalVideoCount: int
    lastLearnedAt: datetime | None
    startedAt: datetime | None
    completedAt: datetime | None


class LearnerStatisticsListData(BaseModel):
    items: list[LearnerStatisticsItem]
    total: int
    page: int
    pageSize: int
    totalPages: int
