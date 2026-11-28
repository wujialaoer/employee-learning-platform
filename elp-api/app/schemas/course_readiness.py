"""课程就绪校验的不可变快照与结构化问题模型。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

CourseSensitivity = Literal["NORMAL", "SENSITIVE"]
CoverStatus = Literal["PENDING", "READY", "PLACEHOLDER"]
VideoStatus = Literal["UPLOADING", "PROCESSING", "READY", "FAILED"]


class ReadinessVideo(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    chapterId: str
    title: str
    enabled: bool
    status: VideoStatus
    durationSec: int | None
    width: int | None
    height: int | None


class ReadinessChapter(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    title: str
    enabled: bool
    videos: tuple[ReadinessVideo, ...]


class CourseReadinessSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    title: str
    categoryId: str
    summary: str
    sensitivity: CourseSensitivity
    coverStatus: CoverStatus
    chapters: tuple[ReadinessChapter, ...]


class ReadinessIssue(BaseModel):
    code: str
    message: str
    field: str | None = None
    chapterId: str | None = None
    videoId: str | None = None


class CourseReadinessResult(BaseModel):
    ready: bool
    issues: list[ReadinessIssue]
