"""学员课程中心与课程详情契约模型（API 设计 §8.4、§8.5）。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

CourseSort = Literal["latest", "recentlyLearned", "rating"]
LearningStatus = Literal["NOT_STARTED", "IN_PROGRESS", "COMPLETED"]
LearningAction = Literal["START", "CONTINUE", "REVIEW"]
VideoLearningStatus = Literal["NOT_STARTED", "IN_PROGRESS", "COMPLETED"]
LearningAssistStatus = Literal["DISABLED", "PENDING", "PROCESSING", "READY", "EMPTY", "FAILED"]


class CategorySummary(BaseModel):
    id: str
    name: str


class LecturerSummary(BaseModel):
    id: str
    displayName: str


class CourseCoverData(BaseModel):
    status: Literal["PENDING", "READY", "PLACEHOLDER"]
    url: str | None


class LearningAssistData(BaseModel):
    status: LearningAssistStatus


class LearningSummary(BaseModel):
    status: LearningStatus
    completedVideoCount: int
    totalVideoCount: int
    lastLearnedAt: str | None = None
    nextVideoId: str | None = None
    action: LearningAction


class LearnerCapabilities(BaseModel):
    canLearn: bool
    canViewDetail: bool
    canRate: bool
    canComment: bool
    canTakeQuiz: bool = False


class CourseCatalogItem(BaseModel):
    id: str
    title: str
    sensitivity: Literal["NORMAL", "SENSITIVE"]
    summary: str
    category: CategorySummary
    lecturer: LecturerSummary
    cover: CourseCoverData
    videoCount: int
    totalDurationSec: int
    learnerCount: int
    averageRating: float | None
    ratingCount: int
    quizEnabled: bool = False
    learning: LearningSummary
    learningAssist: LearningAssistData
    capabilities: LearnerCapabilities


class CourseListData(BaseModel):
    items: list[CourseCatalogItem]
    total: int
    page: int
    pageSize: int
    totalPages: int


class CourseListQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    keyword: str | None = Field(default=None, max_length=100)
    categoryId: str | None = None
    sort: CourseSort = "latest"
    page: int = Field(default=1, ge=1)
    pageSize: int = Field(default=20, ge=1, le=100)

    @field_validator("keyword", "categoryId", mode="before")
    @classmethod
    def normalize_optional_text(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value


class CourseDetailHeader(BaseModel):
    id: str
    title: str
    sensitivity: Literal["NORMAL", "SENSITIVE"]
    summary: str
    category: CategorySummary
    lecturer: LecturerSummary
    cover: CourseCoverData
    videoCount: int
    totalDurationSec: int
    learnerCount: int
    averageRating: float | None
    ratingCount: int
    publishedAt: str


class CourseVideoDirectoryItem(BaseModel):
    id: str
    title: str
    durationSec: int
    sortOrder: int
    status: VideoLearningStatus
    lastPositionSec: int


class CourseChapterDirectoryItem(BaseModel):
    id: str
    title: str
    sortOrder: int
    videos: list[CourseVideoDirectoryItem]


class ViewerCapabilities(BaseModel):
    canLearn: bool
    canRate: bool
    canComment: bool
    canReplyComments: bool = False
    canTakeQuiz: bool = False
    canManageCourse: bool


class CourseQuizSummary(BaseModel):
    enabled: bool
    title: str
    questionCount: int
    totalScore: int


class CourseDetailData(BaseModel):
    course: CourseDetailHeader
    learning: LearningSummary
    chapters: list[CourseChapterDirectoryItem]
    quiz: CourseQuizSummary | None = None
    learningAssist: LearningAssistData
    viewerCapabilities: ViewerCapabilities
