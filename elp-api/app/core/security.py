import base64
import hashlib
import hmac
import re
import secrets
import threading
from collections import OrderedDict
from datetime import UTC, datetime, timedelta

PRE_CSRF_TTL_SECONDS = 900
PRE_CSRF_REPLAY_MAX_ENTRIES = 10_000
_PRE_CSRF_PATTERN = re.compile(r"[A-Za-z0-9_-]{32,}\.[0-9]+\.[A-Za-z0-9_-]{43}")

# A configured deployment secret keeps signatures stable across API workers. The random
# process-local fallback is only for local/test environments without configured secrets.
_FALLBACK_AUTH_KEY = secrets.token_bytes(32)


def utc_now() -> datetime:
    """Return a UTC-naive datetime for MariaDB DATETIME(6) columns."""
    return datetime.now(UTC).replace(tzinfo=None)


def as_api_datetime(value: datetime) -> datetime:
    """Return an aware UTC datetime that Pydantic serializes with a trailing Z."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def auth_key(configured_secret: str) -> bytes:
    if configured_secret:
        return hashlib.sha256(b"elp-auth-key\0" + configured_secret.encode("utf-8")).digest()
    return _FALLBACK_AUTH_KEY


def random_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def hmac_compare_digest(left: str, right: str) -> bool:
    return hmac.compare_digest(left.encode("utf-8"), right.encode("utf-8"))


def _base64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def derive_session_csrf(session_token: str, key: bytes) -> str:
    """Derive a recoverable, session-bound CSRF token without storing its plaintext."""
    digest = hmac.new(
        key,
        b"elp-session-csrf\0" + session_token.encode("ascii"),
        hashlib.sha256,
    ).digest()
    return _base64url(digest)


class _PreCSRFReplayStore:
    """Process-local one-time pre-CSRF replay guard (single-worker baseline, bounded)."""

    def __init__(self, *, max_entries: int = PRE_CSRF_REPLAY_MAX_ENTRIES) -> None:
        self._max_entries = max_entries
        self._consumed: OrderedDict[str, int] = OrderedDict()
        self._lock = threading.Lock()

    def is_consumed(self, token: str, now_epoch: int) -> bool:
        key = token_hash(token)
        with self._lock:
            self._purge(now_epoch)
            return key in self._consumed

    def consume(self, token: str, expires_epoch: int, now_epoch: int) -> bool:
        key = token_hash(token)
        with self._lock:
            self._purge(now_epoch)
            if key in self._consumed:
                return False
            while len(self._consumed) >= self._max_entries:
                self._consumed.popitem(last=False)
            self._consumed[key] = expires_epoch
            return True

    def _purge(self, now_epoch: int) -> None:
        expired = [key for key, expiry in self._consumed.items() if expiry <= now_epoch]
        for key in expired:
            del self._consumed[key]


_pre_csrf_replay_store = _PreCSRFReplayStore()


def issue_pre_csrf(
    key: bytes,
    *,
    now: datetime | None = None,
    ttl_seconds: int = PRE_CSRF_TTL_SECONDS,
) -> tuple[str, datetime]:
    issued_at = now or utc_now()
    expires_at = issued_at + timedelta(seconds=ttl_seconds)
    expires_epoch = int(expires_at.replace(tzinfo=UTC).timestamp())
    nonce = random_token()
    payload = f"{nonce}.{expires_epoch}"
    signature = _base64url(hmac.new(key, payload.encode("ascii"), hashlib.sha256).digest())
    return f"{payload}.{signature}", expires_at


def _parse_pre_csrf(token: str, key: bytes, now: datetime) -> tuple[bool, int]:
    if not token.isascii() or not _PRE_CSRF_PATTERN.fullmatch(token):
        return False, 0
    parts = token.split(".")
    if len(parts) != 3 or len(token) > 512:
        return False, 0
    nonce, expires_text, supplied_signature = parts
    if len(nonce) < 32 or not expires_text.isdecimal():
        return False, 0
    try:
        expires_epoch = int(expires_text)
    except ValueError:
        return False, 0
    payload = f"{nonce}.{expires_epoch}"
    expected_signature = _base64url(
        hmac.new(key, payload.encode("ascii"), hashlib.sha256).digest()
    )
    if not hmac.compare_digest(supplied_signature, expected_signature):
        return False, expires_epoch
    now_epoch = int(now.replace(tzinfo=UTC).timestamp())
    return expires_epoch > now_epoch, expires_epoch


def validate_pre_csrf_binding(
    header_token: str | None,
    cookie_token: str | None,
    key: bytes,
    *,
    now: datetime | None = None,
) -> bool:
    if not header_token or not cookie_token:
        return False
    if not hmac.compare_digest(header_token.encode("utf-8"), cookie_token.encode("utf-8")):
        return False
    checked_at = now or utc_now()
    valid, _ = _parse_pre_csrf(header_token, key, checked_at)
    if not valid:
        return False
    return not _pre_csrf_replay_store.is_consumed(
        header_token,
        int(checked_at.replace(tzinfo=UTC).timestamp()),
    )


def consume_pre_csrf(token: str, key: bytes, *, now: datetime | None = None) -> bool:
    checked_at = now or utc_now()
    valid, expires_epoch = _parse_pre_csrf(token, key, checked_at)
    if not valid:
        return False
    return _pre_csrf_replay_store.consume(
        token,
        expires_epoch,
        int(checked_at.replace(tzinfo=UTC).timestamp()),
    )
