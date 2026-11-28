"""P0 学习辅助内容响应模型（API 设计 §12.2）。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

LearningAssistStatus = Literal["DISABLED", "PENDING", "PROCESSING", "READY", "EMPTY", "FAILED"]


class LearningAssistSource(BaseModel):
    chapterId: str
    videoId: str
    title: str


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
