"""学习会话创建/恢复契约模型（API 设计 §8.6）。"""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class CreateLearningSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sessionKey: UUID
    videoId: UUID | None = None


class CurrentVideoData(BaseModel):
    id: str
    chapterId: str
    title: str
    durationSec: int


class SessionLearningData(BaseModel):
    status: Literal["NOT_STARTED", "IN_PROGRESS", "COMPLETED"]
    completedVideoCount: int
    totalVideoCount: int


class PlaybackData(BaseModel):
    completed: bool
    startMode: Literal["RESUME", "FROM_START"]
    recommendedStartSec: int
    resumePositionSec: int


class LearningSessionData(BaseModel):
    sessionId: str
    sessionKey: str
    nextSequence: int
    expiresAt: datetime
    currentVideo: CurrentVideoData
    learning: SessionLearningData
    playback: PlaybackData
