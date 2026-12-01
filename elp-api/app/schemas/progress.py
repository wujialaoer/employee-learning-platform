"""视频进度查询与保存 DTO。"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class VideoProgressData(BaseModel):
    videoId: str
    status: Literal["NOT_STARTED", "IN_PROGRESS", "COMPLETED"]
    positionSec: float
    durationSec: int
    validWatchedSec: float
    completed: bool
    lastSequence: int
    nextSequence: int
    progressVersion: int
    updatedAt: datetime | None


class VideoProgressSaveData(VideoProgressData):
    processingResult: Literal["APPLIED", "STALE"]


class SaveVideoProgressRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sessionId: str = Field(min_length=1, max_length=36)
    eventId: str = Field(min_length=1, max_length=36)
    sequence: int = Field(ge=1)
    positionSec: Decimal = Field(ge=0)
    watchedDeltaSec: Decimal = Field(ge=0, le=86400)
    clientOccurredAt: datetime
