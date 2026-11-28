"""视频上传初始化与确认契约模型（API 设计 §9.8）。"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.curriculum import VideoData


class InitializeUploadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chapterId: str = Field(min_length=36, max_length=36)
    title: str = Field(min_length=1, max_length=100)
    fileName: str = Field(min_length=1, max_length=255)
    sizeBytes: int = Field(ge=1)
    contentType: str = Field(min_length=1, max_length=100)

    @field_validator("chapterId", "title", "fileName", "contentType", mode="before")
    @classmethod
    def normalize_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class UploadData(BaseModel):
    videoId: str
    uploadId: str
    status: str
    uploadUrl: str
    uploadMethod: str = "POST"
    fileField: str = "file"
    expiresAt: str
    formFields: dict[str, str]
    minSizeBytes: int = 1
    maxSizeBytes: int
    quotaBytes: int
    usedBytes: int


class CompleteUploadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    uploadId: str = Field(min_length=36, max_length=36)

    @field_validator("uploadId", mode="before")
    @classmethod
    def normalize_upload_id(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class UploadCompleteData(BaseModel):
    video: VideoData
    status: str
    quotaBytes: int
    usedBytes: int
