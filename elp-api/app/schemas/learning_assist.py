"""P0 学习辅助内容响应模型（API 设计 §12.2）。"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import (
    BaseModel,
    Field,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)

LearningAssistStatus = Literal["DISABLED", "PENDING", "PROCESSING", "READY", "EMPTY", "FAILED"]


class LearningAssistSource(BaseModel):
    chapterId: str
    videoId: str
    title: str
    startSec: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    endSec: float | None = Field(default=None, ge=0, allow_inf_nan=False)

    @model_serializer(mode="wrap")
    def serialize_source(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        return {key: value for key, value in handler(self).items() if value is not None}

    @model_validator(mode="after")
    def validate_time_range(self) -> LearningAssistSource:
        if (self.startSec is None) != (self.endSec is None):
            raise ValueError("startSec and endSec must be provided together")
        if self.startSec is not None and self.endSec is not None and self.endSec <= self.startSec:
            raise ValueError("endSec must be greater than startSec")
        return self


class LearningAssistQuestion(BaseModel):
    id: str
    question: str
    answer: str
    source: LearningAssistSource


class LearningAssistData(BaseModel):
    courseId: str
    status: LearningAssistStatus
    summary: str | None = None
    questions: list[LearningAssistQuestion] = []
    disclaimer: str | None = None
    generatedAt: str | None = None
