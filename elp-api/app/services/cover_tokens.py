"""版本化课程封面令牌：使用认证加密隐藏对象键与课程元数据。"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
from dataclasses import dataclass
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_TOKEN_PREFIX = "cov2_"
_TOKEN_AAD = b"elp-course-cover-v2"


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


def _key(secret: str | bytes) -> bytes:
    raw = secret.encode("utf-8") if isinstance(secret, str) else secret
    return hashlib.sha256(b"elp-cover-token-key\0" + raw).digest()


def _encode(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _decode(value: str) -> dict[str, Any]:
    raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    payload = json.loads(raw)
    if not isinstance(payload, dict):
        raise ValueError("invalid token")
    return payload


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
    ).encode("ascii")
    nonce = os.urandom(12)
    ciphertext = AESGCM(_key(secret)).encrypt(nonce, payload, _TOKEN_AAD)
    encoded = base64.urlsafe_b64encode(nonce + ciphertext).rstrip(b"=").decode("ascii")
    return f"{_TOKEN_PREFIX}{encoded}"


def verify_cover_token(token: str, secret: str | bytes) -> CoverToken | None:
    try:
        if not token.startswith(_TOKEN_PREFIX) or not token.isascii() or len(token) > 4096:
            return None
        encoded = token[len(_TOKEN_PREFIX) :]
        raw = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
        if len(raw) < 28:
            return None
        nonce, ciphertext = raw[:12], raw[12:]
        payload = AESGCM(_key(secret)).decrypt(nonce, ciphertext, _TOKEN_AAD)
        data = _decode(payload.decode("ascii"))
        if not isinstance(data, dict):
            return None
        return CoverToken(
            course_id=str(data["courseId"]),
            object_key=str(data["objectKey"]),
            source_video_id=str(data["sourceVideoId"]),
            course_version=int(data["courseVersion"]),
        )
    except (InvalidTag, ValueError, TypeError, KeyError, json.JSONDecodeError, binascii.Error):
        return None
