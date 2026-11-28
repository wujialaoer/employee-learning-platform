"""单段 HTTP Range 解析。"""

from __future__ import annotations

import re
from dataclasses import dataclass

_RANGE = re.compile(r"^bytes=(\d*)-(\d*)$")


@dataclass(frozen=True)
class ByteRange:
    start: int
    end: int

    @property
    def length(self) -> int:
        return self.end - self.start + 1

    @property
    def header(self) -> str:
        return f"bytes {self.start}-{self.end}"


class InvalidRange(ValueError):
    pass


def parse_range(
    value: str | None,
    total_size: int,
    *,
    if_range: str | None,
    etag: str,
) -> ByteRange | None:
    if total_size <= 0:
        raise InvalidRange
    if if_range is not None and if_range != etag:
        return None
    if value is None or not value.strip():
        return None
    match = _RANGE.fullmatch(value.strip())
    if match is None or "," in value:
        raise InvalidRange
    first, last = match.groups()
    if not first and not last:
        raise InvalidRange
    if not first:
        suffix = int(last)
        if suffix <= 0:
            raise InvalidRange
        start = max(total_size - suffix, 0)
        end = total_size - 1
    else:
        start = int(first)
        if start >= total_size:
            raise InvalidRange
        end = total_size - 1 if not last else min(int(last), total_size - 1)
        if end < start:
            raise InvalidRange
    return ByteRange(start=start, end=end)
