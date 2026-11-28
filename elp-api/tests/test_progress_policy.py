"""P0-14B 有效观看、倍速、重复周期与完成阈值测试。"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

import pytest

from app.services.progress_events import ProgressEventInput
from app.services.progress_policy import calculate_progress
from app.services.progress_repository import ProgressState

NOW = datetime(2026, 11, 28, 0, 0, 0)


def state(**overrides: object) -> ProgressState:
    data = {
        "id": "progress-1",
        "position_sec": Decimal("0"),
        "duration_sec": 600,
        "valid_watched_sec": Decimal("0"),
        "status": "NOT_STARTED",
        "completed_at": None,
        "last_sequence": 0,
        "last_watched_at": NOW,
        "version": 0,
        "updated_at": NOW,
    }
    data.update(overrides)
    return ProgressState(**data)


def event(position: str, delta: str) -> ProgressEventInput:
    return ProgressEventInput(
        event_id="event-1",
        session_id="session-1",
        sequence=1,
        position_sec=Decimal(position),
        watched_delta_sec=Decimal(delta),
        client_occurred_at=NOW - timedelta(days=1),
    )


def calculate(
    previous: ProgressState, value: ProgressEventInput, elapsed: float = 10, threshold: float = 0.9
):
    return calculate_progress(
        previous,
        value,
        received_at=NOW + timedelta(seconds=elapsed),
        completion_threshold_ratio=threshold,
    )


def test_continuous_play_uses_minimum_of_declared_forward_and_speed_limit() -> None:
    assert calculate(state(), event("10", "10")).valid_delta_sec == Decimal("10")
    assert calculate(state(), event("10", "20")).valid_delta_sec == Decimal("10")
    assert calculate(state(), event("30", "30")).valid_delta_sec == Decimal("20")


def test_pause_backward_and_negative_delta_do_not_count() -> None:
    assert calculate(state(), event("0", "10")).valid_delta_sec == 0
    assert calculate(state(position_sec=Decimal("100")), event("50", "10")).valid_delta_sec == 0
    assert calculate(state(), event("10", "-5")).valid_delta_sec == 0


def test_repeated_play_cycle_can_exceed_duration_and_complete() -> None:
    previous = state(position_sec=Decimal("590"), valid_watched_sec=Decimal("550"))
    seek = calculate(previous, event("10", "10"))
    assert seek.valid_delta_sec == 0

    new_cycle = state(position_sec=Decimal("10"), valid_watched_sec=Decimal("550"))
    result = calculate(new_cycle, event("20", "10"))
    assert result.valid_delta_sec == Decimal("10")
    assert result.completed is True


def test_completion_threshold_boundary_and_no_regression() -> None:
    below = state(valid_watched_sec=Decimal("539.99"))
    exact = state(valid_watched_sec=Decimal("540"))
    completed = state(status="COMPLETED", completed_at=NOW, valid_watched_sec=Decimal("600"))

    assert calculate(below, event("0", "0"), elapsed=0).completed is False
    assert calculate(exact, event("0", "0"), elapsed=0).completed is True
    assert calculate(completed, event("0", "0"), elapsed=0).completed is True


@pytest.mark.parametrize(("duration", "threshold"), [(0, 0.9), (600, 0), (600, 1.1)])
def test_invalid_duration_or_threshold_is_rejected(duration: int, threshold: float) -> None:
    with pytest.raises(ValueError):
        calculate(state(duration_sec=duration), event("0", "0"), threshold=threshold)
