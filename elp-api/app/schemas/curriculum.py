"""章节与视频管理契约模型（API 设计 §9.7～§9.9）。"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator

ChapterTitle = str
VideoStatus = str

TITLE_MIN_LENGTH = 1
TITLE_MAX_LENGTH = 100


class ChapterData(BaseModel):
    id: str
    title: str
    sortOrder: int
    enabled: bool
    version: int


class VideoData(BaseModel):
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


class ChapterMutationData(BaseModel):
    chapter: ChapterData
    courseVersion: int


class VideoMutationData(BaseModel):
    video: VideoData
    courseVersion: int


class CurriculumDeleteData(BaseModel):
    courseVersion: int


class CreateChapterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=TITLE_MIN_LENGTH, max_length=TITLE_MAX_LENGTH)
    sortOrder: int = Field(default=0, ge=0)
    enabled: bool = True

    @field_validator("title", mode="before")
    @classmethod
    def normalize_title(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class UpdateChapterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(
        default=None, min_length=TITLE_MIN_LENGTH, max_length=TITLE_MAX_LENGTH
    )
    sortOrder: int | None = Field(default=None, ge=0)
    enabled: bool | None = None
    version: int = Field(ge=0)

    @field_validator("title", mode="before")
    @classmethod
    def normalize_title(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class UpdateVideoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(
        default=None, min_length=TITLE_MIN_LENGTH, max_length=TITLE_MAX_LENGTH
    )
    sortOrder: int | None = Field(default=None, ge=0)
    enabled: bool | None = None
    version: int = Field(ge=0)

    @field_validator("title", mode="before")
    @classmethod
    def normalize_title(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value
