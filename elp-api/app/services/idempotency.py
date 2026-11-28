"""接口幂等记录、规范化指纹与并发 claim 恢复。"""

from __future__ import annotations

import hashlib
import json
from datetime import timedelta
from typing import Any
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.security import utc_now
from app.services.session import AuthError

IDEMPOTENCY_RETENTION = timedelta(hours=24)
IDEMPOTENCY_KEY_MAX_LENGTH = 128


def require_idempotency_key(value: str | None) -> str:
    key = "" if value is None else value.strip()
    if not key or len(key) > IDEMPOTENCY_KEY_MAX_LENGTH:
        raise AuthError(400, "INVALID_REQUEST", "Idempotency-Key is required")
    return key


def request_fingerprint(payload: object) -> str:
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _row(db: Session, user_id: str, path: str, key: str) -> Any:
    return (
        db.execute(
            text(
                "SELECT request_hash, response_snapshot FROM idempotency_keys"
                " WHERE user_id = :user_id AND path = :path AND idempotency_key = :key"
            ),
            {"user_id": user_id, "path": path, "key": key},
        )
        .mappings()
        .first()
    )


def replay(
    db: Session,
    *,
    user_id: str,
    path: str,
    key: str,
    fingerprint: str,
) -> dict[str, Any] | None:
    row = _row(db, user_id, path, key)
    if row is None:
        return None
    if str(row["request_hash"]) != fingerprint:
        raise AuthError(409, "IDEMPOTENCY_CONFLICT", "Idempotency key request conflict")
    snapshot = row["response_snapshot"]
    if isinstance(snapshot, str):
        snapshot = json.loads(snapshot)
    if not isinstance(snapshot, dict):
        raise AuthError(500, "INTERNAL_ERROR", "Invalid idempotency snapshot")
    return snapshot


def store(
    db: Session,
    *,
    user_id: str,
    path: str,
    key: str,
    fingerprint: str,
    response_snapshot: dict[str, Any],
) -> None:
    now = utc_now()
    db.execute(
        text(
            "DELETE FROM idempotency_keys"
            " WHERE user_id = :user_id AND path = :path AND idempotency_key = :key"
            "   AND expires_at <= :now"
        ),
        {"user_id": user_id, "path": path, "key": key, "now": now},
    )
    db.execute(
        text(
            "INSERT INTO idempotency_keys"
            " (id, user_id, path, idempotency_key, request_hash, response_snapshot,"
            "  created_at, expires_at)"
            " VALUES (:id, :user_id, :path, :key, :fingerprint, :snapshot, :now, :expires_at)"
        ),
        {
            "id": str(uuid4()),
            "user_id": user_id,
            "path": path,
            "key": key,
            "fingerprint": fingerprint,
            "snapshot": json.dumps(response_snapshot, ensure_ascii=False, separators=(",", ":")),
            "now": now,
            "expires_at": now + IDEMPOTENCY_RETENTION,
        },
    )


def recover_concurrent_claim(
    db: Session,
    exc: DBAPIError,
    *,
    user_id: str,
    path: str,
    key: str,
    fingerprint: str,
) -> dict[str, Any]:
    db.rollback()
    recovered = replay(db, user_id=user_id, path=path, key=key, fingerprint=fingerprint)
    if recovered is not None:
        return recovered
    raise AuthError(409, "IDEMPOTENCY_CONFLICT", "Idempotency key request conflict") from exc
