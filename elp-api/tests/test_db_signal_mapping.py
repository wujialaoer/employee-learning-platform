"""数据库触发器 SIGNAL 与业务错误码映射的一致性测试（AGENTS §4/§6）。"""

from __future__ import annotations

import re
from pathlib import Path

from app.services.course_access import DB_SIGNAL_ERRORS

SCHEMA_SQL = (
    Path(__file__).resolve().parents[2]
    / "preparation"
    / "database"
    / "schema"
    / "02_constraints_indexes.sql"
)

_SIGNAL_LITERAL = re.compile(r"MESSAGE_TEXT\s*=\s*'([A-Z0-9_]+)")


def test_every_trigger_signal_is_mapped_to_a_business_error() -> None:
    """未映射的 SIGNAL 会表现为 500，而不是可预期的 409/422 业务错误。"""
    signals = set(_SIGNAL_LITERAL.findall(SCHEMA_SQL.read_text(encoding="utf-8")))
    assert signals, "触发器 SIGNAL 清单解析失败，SQL 路径或写法可能已变化"
    unmapped = sorted(signals - DB_SIGNAL_ERRORS.keys())
    assert not unmapped, f"未映射的触发器 SIGNAL: {unmapped}"


def test_mapped_signals_use_api_error_vocabulary() -> None:
    """映射目标必须是 API §16 已定义的 4xx 业务码，状态码不得为 5xx。"""
    for signal, (status, code) in DB_SIGNAL_ERRORS.items():
        assert status in {400, 403, 404, 409, 413, 422}, f"{signal} 状态码越界: {status}"
        assert re.fullmatch(r"[A-Z][A-Z0-9_]{3,}", code), f"{signal} 业务码命名非法: {code}"
