"""接口幂等记录、规范化指纹与并发 claim 恢复。"""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import datetime, timedelta
from typing import Any
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import auth_key, utc_now
from app.services.session import AuthError

IDEMPOTENCY_RETENTION = timedelta(hours=24)
IDEMPOTENCY_KEY_MAX_LENGTH = 128
# 未配置部署密钥时退化为进程随机密钥（与 auth_key 的本地回退一致），而不是可公开
# 推导的常量；否则 idempotency_keys.request_hash 可被离线验证请求体中的敏感字段。
# 生产启动由 config.validate_security_boundaries 强制密钥非空。


def require_idempotency_key(value: str | None) -> str:
    key = "" if value is None else value.strip()
    if not key or len(key) > IDEMPOTENCY_KEY_MAX_LENGTH:
        raise AuthError(400, "INVALID_REQUEST", "Idempotency-Key is required")
    return key


def request_fingerprint(payload: object, *, key: str | bytes | None = None) -> str:
    """HMAC-SHA256 请求摘要。

    使用部署签名密钥而不是裸 SHA-256，避免含敏感字段（如临时密码）的请求体
    在 ``idempotency_keys.request_hash`` 中留下可被离线枚举验证的哈希。
    """
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    secret: str | bytes = key if key is not None else get_settings().auth_signing_secret
    if isinstance(secret, str):
        secret = secret.encode("utf-8")
    if not secret:
        secret = auth_key("")
    return hmac.new(secret, canonical.encode("utf-8"), hashlib.sha256).hexdigest()


def _row(db: Session, user_id: str, path: str, key: str, *, lock_row: bool) -> Any:
    statement = (
        "SELECT id, request_hash, response_snapshot, expires_at FROM idempotency_keys"
        " WHERE user_id = :user_id AND path = :path AND idempotency_key = :key"
    )
    if lock_row:
        statement += " FOR UPDATE"
    return (
        db.execute(text(statement), {"user_id": user_id, "path": path, "key": key})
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
    lock_row: bool = False,
) -> dict[str, Any] | None:
    """返回首次响应快照；过期记录删除后按新请求处理。

    ``lock_row=True`` 使用当前读（FOR UPDATE），供并发重放场景（如课程审核决策或提交）
    在资源行锁之后重读已提交的幂等记录，绕过 REPEATABLE READ 旧快照。
    """
    row = _row(db, user_id, path, key, lock_row=lock_row)
    if row is None:
        return None
    expires_at = row["expires_at"]
    if isinstance(expires_at, datetime) and expires_at <= utc_now():
        db.execute(text("DELETE FROM idempotency_keys WHERE id = :id"), {"id": str(row["id"])})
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


def cleanup_expired_keys(db: Session, *, limit: int = 1000) -> int:
    """Worker 每日清理过期幂等记录，防止 idempotency_keys 无界增长。"""
    result = db.execute(
        text("DELETE FROM idempotency_keys WHERE expires_at <= :now LIMIT :limit"),
        {"now": utc_now(), "limit": limit},
    )
    db.commit()
    return int(getattr(result, "rowcount", 0) or 0)
