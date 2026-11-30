"""统计查询与响应 DTO。"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StatisticsQuery(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    date_from: date | None = Field(default=None, alias="dateFrom")
    date_to: date | None = Field(default=None, alias="dateTo")
    course_id: str | None = Field(default=None, alias="courseId")
    category_id: str | None = Field(default=None, alias="categoryId")
    lecturer_id: str | None = Field(default=None, alias="lecturerId")

    @model_validator(mode="after")
    def normalize_range(self) -> StatisticsQuery:
        today = datetime.now(ZoneInfo("Asia/Shanghai")).date()
        start = self.date_from or today - timedelta(days=29)
        end = self.date_to or today
        if start > end:
            raise ValueError("dateFrom must not be after dateTo")
        if (end - start).days + 1 > 366:
            raise ValueError("date range must not exceed 366 days")
        object.__setattr__(self, "date_from", start)
        object.__setattr__(self, "date_to", end)
        return self


class TrendQuery(StatisticsQuery):
    interval: Literal["day"] = "day"


class LecturerRef(BaseModel):
    id: str
    displayName: str


class Metrics(BaseModel):
    learnerCount: int
    learningSessionCount: int
    inProgressLearnerCount: int
    completedLearnerCount: int
    completedVideoCount: int
    ratingCount: int
    averageRating: float | None


class LearningStatusDistribution(BaseModel):
    notStartedCount: int
    inProgressCount: int
    completedCount: int


class CourseRanking(BaseModel):
    courseId: str
    courseTitle: str
    lecturer: LecturerRef
    learnerCount: int
    inProgressLearnerCount: int
    completedLearnerCount: int
    completedVideoCount: int
    ratingCount: int
    averageRating: float | None


class CompletedCourseComparison(BaseModel):
    courseId: str
    courseTitle: str
    completedLearnerCount: int
    previousCompletedLearnerCount: int


class CommentSummary(BaseModel):
    visibleCount: int
    hiddenCount: int


class StatisticsOverviewData(BaseModel):
    scope: Literal["OWN_COURSES", "ALL_COURSES"]
    dateRange: dict[str, date]
    metrics: Metrics
    learningStatusDistribution: LearningStatusDistribution
    courseRankings: list[CourseRanking]
    completedCourseComparison: list[CompletedCourseComparison]
    commentSummary: CommentSummary


class TrendItem(BaseModel):
    date: date
    learnerCount: int
    learningSessionCount: int
    completedVideoCount: int


class StatisticsTrendData(BaseModel):
    items: list[TrendItem]


class AdminDashboardSummary(BaseModel):
    pendingReviewCount: int
    courseCount: int
    publishedCourseCount: int
    learnerCount: int
    pendingModerationCount: int


class AdminAuditRecord(BaseModel):
    id: str
    courseId: str
    courseTitle: str
    action: str
    operator: LecturerRef
    fromStatus: str | None
    toStatus: str
    reason: str | None
    createdAt: str


class AdminDashboardData(BaseModel):
    summary: AdminDashboardSummary
    learningStatusDistribution: LearningStatusDistribution
    recentAuditRecords: list[AdminAuditRecord]
