"""统计查询与响应 DTO（1222 核心闭环，API 设计 §11.2、§12.3）。"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, model_validator

StatisticsRangePreset = Literal["30d", "90d", "all"]


class StatisticsQuery(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    date_from: date | None = Field(default=None, alias="dateFrom")
    date_to: date | None = Field(default=None, alias="dateTo")
    range: StatisticsRangePreset | None = Field(default=None)
    course_id: str | None = Field(default=None, alias="courseId")
    category_id: str | None = Field(default=None, alias="categoryId")
    lecturer_id: str | None = Field(default=None, alias="lecturerId")

    @model_validator(mode="after")
    def normalize_range(self) -> StatisticsQuery:
        if self.range == "all" and self.date_from is None and self.date_to is None:
            return self
        today = datetime.now(ZoneInfo("Asia/Shanghai")).date()
        default_days = 89 if self.range == "90d" else 29
        start = self.date_from or today - timedelta(days=default_days)
        end = self.date_to or today
        if start > end:
            raise ValueError("dateFrom must not be after dateTo")
        if (end - start).days + 1 > 366:
            raise ValueError("date range must not exceed 366 days")
        object.__setattr__(self, "date_from", start)
        object.__setattr__(self, "date_to", end)
        return self


class LecturerRef(BaseModel):
    id: str
    displayName: str


class CategoryRef(BaseModel):
    id: str
    name: str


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
    category: CategoryRef
    lecturer: LecturerRef
    status: str
    learnerCount: int
    learningSessionCount: int
    inProgressLearnerCount: int
    completedLearnerCount: int
    completedVideoCount: int
    ratingCount: int
    averageRating: float | None


class CommentSummary(BaseModel):
    visibleCount: int
    hiddenCount: int


class StatisticsOverviewData(BaseModel):
    scope: Literal["OWN_COURSES", "ALL_COURSES"]
    dateRange: dict[str, date | None]
    metrics: Metrics
    learningStatusDistribution: LearningStatusDistribution
    commentSummary: CommentSummary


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
    lecturer: LecturerRef
    action: str
    operator: LecturerRef
    fromStatus: str | None
    toStatus: str
    courseVersion: int
    reason: str | None
    createdAt: str


class AdminDashboardData(BaseModel):
    summary: AdminDashboardSummary
    learningStatusDistribution: LearningStatusDistribution
    recentAuditRecords: list[AdminAuditRecord]
