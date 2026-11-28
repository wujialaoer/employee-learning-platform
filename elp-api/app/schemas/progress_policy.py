"""有效观看策略配置快照。"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ProgressPolicyConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    max_playback_rate: float = Field(default=2.0, gt=0)
    completion_threshold_ratio: float = Field(default=0.90, gt=0, le=1)
