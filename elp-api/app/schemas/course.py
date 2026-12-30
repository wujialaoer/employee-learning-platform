"""课程管理契约模型（1222 核心闭环，API 设计 §2.4、§5.3、§5.6、§9.2～§9.6、§11.2）。"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

CourseStatus = Literal["DRAFT", "PENDING_REVIEW", "PUBLISHED", "REJECTED", "OFFLINE"]
CoverStatus = Literal["PENDING", "READY", "PLACEHOLDER"]
VideoStatus = Literal["UPLOADING", "PROCESSING", "READY", "FAILED"]
AuditAction = Literal["SUBMIT", "APPROVE", "REJECT", "OFFLINE", "REPUBLISH", "EDIT"]

TITLE_MIN_LENGTH = 1
TITLE_MAX_LENGTH = 100
SUMMARY_MIN_LENGTH = 1
SUMMARY_MAX_LENGTH = 5000
KEYWORD_MAX_LENGTH = 100
PAGE_FIRST = 1
PAGE_DEFAULT = 20
PAGE_SIZE_MAX = 100
UUID_LENGTH = 36

PLACEHOLDER_COVER_URL = "/api/v1/files/course-covers/placeholder"


def naive_utc(value: datetime) -> datetime:
    """把时间参数折成 UTC naive，与数据库 `DATETIME(6)` 存 UTC 的口径一致。"""
    if value.tzinfo is None:
        return value
    return value.astimezone(UTC).replace(tzinfo=None)


def cover_url_for(status: str) -> str | None:
    if status == "READY":
        return None
    return PLACEHOLDER_COVER_URL


class CourseLecturerRef(BaseModel):
    id: str
    displayName: str


class CourseCategoryRef(BaseModel):
    id: str
    name: str
    enabled: bool


class CourseCoverData(BaseModel):
    status: CoverStatus
    url: str | None


class CourseCapabilities(BaseModel):
    canEdit: bool
    canSubmit: bool
    canPreview: bool
    canViewStats: bool


class CourseChapterItem(BaseModel):
    id: str
    title: str
    sortOrder: int
    enabled: bool
    version: int


class CourseVideoItem(BaseModel):
    id: str
    chapterId: str
    title: str
    fileName: str
    sizeBytes: int
    durationSec: int | None
    width: int | None
    height: int | None
    status: VideoStatus
    enabled: bool
    sortOrder: int
    version: int
    failureReason: str | None


class CourseAuditRecordItem(BaseModel):
    id: str
    action: AuditAction
    operator: CourseLecturerRef
    fromStatus: CourseStatus | None
    toStatus: CourseStatus
    reason: str | None
    courseVersion: int
    createdAt: datetime


class ManagementCourseItem(BaseModel):
    courseId: str
    courseTitle: str
    status: CourseStatus
    category: CourseCategoryRef
    lecturer: CourseLecturerRef
    cover: CourseCoverData
    validVideoCount: int
    completedVideoRecordCount: int
    learnerCount: int
    submittedAt: datetime | None
    reviewedAt: datetime | None
    rejectionReason: str | None
    version: int
    updatedAt: datetime
    capabilities: CourseCapabilities


class CourseListData(BaseModel):
    items: list[ManagementCourseItem]
    total: int
    page: int
    pageSize: int
    totalPages: int


class CourseDeleteData(BaseModel):
    courseId: str
    deleted: bool


class DashboardSummaryData(BaseModel):
    courseCount: int
    draftCount: int
    pendingReviewCount: int
    publishedCount: int
    rejectedCount: int
    pendingReplyCount: int


class LecturerDashboardData(BaseModel):
    summary: DashboardSummaryData
    recentCourses: list[ManagementCourseItem]


class CourseDetailData(BaseModel):
    id: str
    title: str
    categoryId: str
    category: CourseCategoryRef
    summary: str
    lecturer: CourseLecturerRef
    status: CourseStatus
    version: int
    rejectionReason: str | None
    cover: CourseCoverData
    chapters: list[CourseChapterItem]
    videos: list[CourseVideoItem]
    capabilities: CourseCapabilities
    submittedAt: datetime | None
    reviewedAt: datetime | None
    createdAt: datetime
    updatedAt: datetime


class CoursePreviewData(BaseModel):
    id: str
    title: str
    categoryId: str
    category: CourseCategoryRef
    summary: str
    status: CourseStatus
    version: int
    lecturer: CourseLecturerRef
    cover: CourseCoverData
    chapters: list[CourseChapterItem]
    videos: list[CourseVideoItem]
    auditRecords: list[CourseAuditRecordItem]
    rejectionReason: str | None
    capabilities: CourseCapabilities
    validVideoCount: int
    completedVideoRecordCount: int
    visibleToLearner: bool
    submittedAt: datetime | None
    reviewedAt: datetime | None
    publishedAt: datetime | None


class CreateCourseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=TITLE_MIN_LENGTH, max_length=TITLE_MAX_LENGTH)
    categoryId: str = Field(min_length=UUID_LENGTH, max_length=UUID_LENGTH)
    summary: str = Field(min_length=SUMMARY_MIN_LENGTH, max_length=SUMMARY_MAX_LENGTH)
    lecturerId: str | None = Field(default=None, min_length=UUID_LENGTH, max_length=UUID_LENGTH)

    @field_validator("title", "summary", mode="before")
    @classmethod
    def normalize_text(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("categoryId", "lecturerId", mode="before")
    @classmethod
    def normalize_id(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


class UpdateCourseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(
        default=None, min_length=TITLE_MIN_LENGTH, max_length=TITLE_MAX_LENGTH
    )
    categoryId: str | None = Field(default=None, min_length=UUID_LENGTH, max_length=UUID_LENGTH)
    summary: str | None = Field(
        default=None, min_length=SUMMARY_MIN_LENGTH, max_length=SUMMARY_MAX_LENGTH
    )
    lecturerId: str | None = Field(default=None, min_length=UUID_LENGTH, max_length=UUID_LENGTH)
    version: int = Field(ge=0)

    @field_validator("title", "summary", mode="before")
    @classmethod
    def normalize_text(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("categoryId", "lecturerId", mode="before")
    @classmethod
    def normalize_id(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


class CourseListQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    keyword: str | None = Field(default=None, max_length=KEYWORD_MAX_LENGTH)
    categoryId: str | None = None
    lecturerId: str | None = None
    status: CourseStatus | None = None
    submittedFrom: datetime | None = None
    submittedTo: datetime | None = None
    page: int = Field(default=PAGE_FIRST, ge=PAGE_FIRST)
    pageSize: int = Field(default=PAGE_DEFAULT, ge=1, le=PAGE_SIZE_MAX)

    @field_validator("keyword", "categoryId", "lecturerId", mode="before")
    @classmethod
    def normalize_optional_text(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @model_validator(mode="after")
    def validate_submit_range(self) -> CourseListQuery:
        if (
            self.submittedFrom is not None
            and self.submittedTo is not None
            and naive_utc(self.submittedFrom) > naive_utc(self.submittedTo)
        ):
            raise ValueError("submittedFrom must not be later than submittedTo")
        return self
