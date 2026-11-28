"""版本化课程封面令牌。"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class CoverToken:
    course_id: str
    object_key: str
    source_video_id: str
    course_version: int


PLACEHOLDER_COVER_URL = "/api/v1/files/course-covers/placeholder"


def signed_cover_url(
    *,
    status: str,
    course_id: str,
    object_key: str | None,
    source_video_id: str | None,
    course_version: int,
    secret: str | bytes,
) -> str | None:
    if status != "READY":
        return PLACEHOLDER_COVER_URL
    if not object_key or not source_video_id:
        return None
    token = issue_cover_token(
        course_id=course_id,
        object_key=object_key,
        source_video_id=source_video_id,
        course_version=course_version,
        secret=secret,
    )
    return f"/api/v1/files/course-covers/{token}"


def _encode(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _decode(value: str) -> dict[str, Any]:
    raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    payload = json.loads(raw)
    if not isinstance(payload, dict):
        raise ValueError("invalid token")
    return payload


def _signature(payload: str, secret: str | bytes) -> str:
    key = secret.encode("utf-8") if isinstance(secret, str) else secret
    return hmac.new(key, payload.encode("ascii"), hashlib.sha256).hexdigest()


def issue_cover_token(
    *,
    course_id: str,
    object_key: str,
    source_video_id: str,
    course_version: int,
    secret: str | bytes,
) -> str:
    payload = _encode(
        {
            "courseId": course_id,
            "objectKey": object_key,
            "sourceVideoId": source_video_id,
            "courseVersion": course_version,
        }
    )
    return f"cov_{payload}.{_signature(payload, secret)}"


def verify_cover_token(token: str, secret: str | bytes) -> CoverToken | None:
    try:
        body, signature = token.rsplit(".", 1)
        prefix, payload = body.split("_", 1)
        if prefix != "cov" or not hmac.compare_digest(signature, _signature(payload, secret)):
            return None
        data = _decode(payload)
        return CoverToken(
            course_id=str(data["courseId"]),
            object_key=str(data["objectKey"]),
            source_video_id=str(data["sourceVideoId"]),
            course_version=int(data["courseVersion"]),
        )
    except ValueError, TypeError, KeyError, json.JSONDecodeError:
        return None
