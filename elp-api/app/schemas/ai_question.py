"""P1 实时 AI 问答请求与响应模型（API 设计 §12.3）。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AIQuestionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=4000)

    @field_validator("question")
    @classmethod
    def normalize_question(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Question must not be blank")
        return normalized


class AICitation(BaseModel):
    chapterId: str
    videoId: str
    title: str
    startSec: int = Field(ge=0)


class AIQuestionData(BaseModel):
    questionId: str
    answer: str
    citations: list[AICitation]
    degraded: bool
    disclaimer: Literal["AI 生成内容仅供参考"] = "AI 生成内容仅供参考"
