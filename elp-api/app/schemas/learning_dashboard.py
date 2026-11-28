"""学习工作台与我的学习契约模型（API 设计 §8.2、§8.3）。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

LearningTab = Literal["learning", "completed"]
LearningAction = Literal["START", "CONTINUE", "REVIEW"]


class LearningCoverData(BaseModel):
    status: Literal["PENDING", "READY", "PLACEHOLDER"]
    url: str | None


class LearningCategory(BaseModel):
    id: str
    name: str


class LearningLecturer(BaseModel):
    id: str
    displayName: str


class LearningAssistData(BaseModel):
    status: Literal["DISABLED", "PENDING", "PROCESSING", "READY", "EMPTY", "FAILED"]


class ContinueLearningData(BaseModel):
    courseId: str
    courseTitle: str
    cover: LearningCoverData
    videoId: str
    videoTitle: str
    lastPositionSec: int
    action: LearningAction


class MyLearningItem(BaseModel):
    courseId: str
    courseTitle: str
    cover: LearningCoverData
    lecturer: LearningLecturer
    category: LearningCategory
    sensitivity: Literal["NORMAL", "SENSITIVE"]
    status: Literal["IN_PROGRESS", "COMPLETED"]
    completedVideoCount: int
    totalVideoCount: int
    lastLearnedAt: str
    nextVideoId: str | None
    action: LearningAction
    learningAssist: LearningAssistData


class LearningSummary(BaseModel):
    learningCourseCount: int
    completedCourseCount: int
    completedVideoCount: int


class LearningDashboardData(BaseModel):
    user: dict[str, str]
    summary: LearningSummary
    continueLearning: ContinueLearningData | None
    recentCourses: list[MyLearningItem]


class MyLearningListData(BaseModel):
    items: list[MyLearningItem]
    total: int
    page: int
    pageSize: int
    totalPages: int


class MyLearningQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tab: LearningTab = "learning"
    keyword: str | None = Field(default=None, max_length=100)
    categoryId: str | None = None
    sort: Literal["recent"] = "recent"
    page: int = Field(default=1, ge=1)
    pageSize: int = Field(default=20, ge=1, le=100)

    @field_validator("keyword", "categoryId", mode="before")
    @classmethod
    def normalize_optional_text(cls, value: object) -> object:
        return value.strip() or None if isinstance(value, str) else value
