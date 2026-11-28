"""连续正向播放的有效观看增量与完成阈值纯策略。"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from app.schemas.progress_policy import ProgressPolicyConfig
from app.services.progress_events import (
    ProgressDecision,
    ProgressEventInput,
)
from app.services.progress_repository import ProgressState


def calculate_progress(
    previous: ProgressState,
    event: ProgressEventInput,
    *,
    received_at: datetime,
    completion_threshold_ratio: float,
    config: ProgressPolicyConfig | None = None,
) -> ProgressDecision:
    if previous.duration_sec <= 0:
        raise ValueError("durationSec must be positive")
    if not 0 < completion_threshold_ratio <= 1:
        raise ValueError("completion_threshold_ratio must be in (0, 1]")
    active = config or ProgressPolicyConfig()
    if active.max_playback_rate <= 0:
        raise ValueError("max_playback_rate must be positive")

    elapsed = max((received_at - previous.last_watched_at).total_seconds(), 0.0)
    forward = max(event.position_sec - previous.position_sec, Decimal(0))
    declared = max(event.watched_delta_sec, Decimal(0))
    allowed = Decimal(str(active.max_playback_rate)) * Decimal(str(elapsed))
    valid_delta = min(declared, forward, allowed)
    position = min(max(event.position_sec, Decimal(0)), Decimal(previous.duration_sec))
    watched = previous.valid_watched_sec + valid_delta
    threshold = Decimal(previous.duration_sec) * Decimal(str(completion_threshold_ratio))
    completed = (
        previous.status == "COMPLETED" or min(watched, Decimal(previous.duration_sec)) >= threshold
    )
    return ProgressDecision(
        position_sec=position,
        valid_delta_sec=valid_delta,
        completed=completed,
    )
