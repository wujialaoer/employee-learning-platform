"""HTTP 单段 Range 解析测试。"""

from __future__ import annotations

import pytest

from app.services.range_parser import InvalidRange, parse_range


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        ("", None),
        ("bytes=0-0", (0, 0)),
        ("bytes=0-4", (0, 4)),
        ("bytes=5-", (5, 9)),
        ("bytes=-3", (7, 9)),
        ("bytes=-20", (0, 9)),
        ("bytes=8-99", (8, 9)),
    ],
)
def test_valid_ranges(value: str | None, expected: tuple[int, int] | None) -> None:
    selected = parse_range(value, 10, if_range=None, etag='"etag"')
    assert selected is None if expected is None else (selected.start, selected.end) == expected


@pytest.mark.parametrize(
    "value",
    [
        "items=0-1",
        "bytes=",
        "bytes=-",
        "bytes=-0",
        "bytes=10-",
        "bytes=5-4",
        "bytes=0-1,3-4",
        "bytes=" + "9" * 5_000 + "-",
        "bytes=-" + "9" * 5_000,
    ],
)
def test_invalid_ranges(value: str) -> None:
    with pytest.raises(InvalidRange):
        parse_range(value, 10, if_range=None, etag='"etag"')


def test_if_range_mismatch_ignores_range() -> None:
    assert parse_range("bytes=0-1", 10, if_range='"old"', etag='"new"') is None


def test_if_range_match_keeps_range() -> None:
    selected = parse_range("bytes=0-1", 10, if_range='"new"', etag='"new"')
    assert selected is not None
    assert (selected.start, selected.end, selected.length) == (0, 1, 2)
