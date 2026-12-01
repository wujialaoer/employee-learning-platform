from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Annotated, Any, cast

from fastapi import Depends, Header, Request
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core import security
from app.core.config import Settings
from app.db.session import get_db
from app.models.session import AuthSession
from app.models.user import User

SESSION_COOKIE_NAME = "elp_session"
PRE_CSRF_COOKIE_NAME = "elp_pre_csrf"
_WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_FORCE_CHANGE_ALLOWED = frozenset(
    {
        ("GET", "/auth/csrf"),
        ("GET", "/users/me"),
        ("PATCH", "/users/me"),
        ("POST", "/users/me/password"),
        ("POST", "/auth/logout"),
    }
)


class AuthError(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        *,
        errors: Sequence[tuple[str, str]] = (),
        headers: dict[str, str] | None = None,
        data: Any | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.errors = tuple(errors)
        self.headers = headers or {}
        self.data = data


@dataclass(frozen=True)
class IssuedSession:
    record: AuthSession
    token: str
    csrf_token: str


@dataclass(frozen=True)
class CurrentSession:
    record: AuthSession
    user: User
    csrf_token: str


def get_app_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


SettingsDependency = Annotated[Settings, Depends(get_app_settings)]
DatabaseDependency = Annotated[Session, Depends(get_db)]


def create_session(
    db: Session,
    user: User,
    settings: Settings,
    *,
    now: datetime | None = None,
) -> IssuedSession:
    issued_at = now or security.utc_now()
    key = security.auth_key(settings.auth_signing_secret)
    token = security.random_token()
    csrf_token = security.derive_session_csrf(token, key)
    record = AuthSession(
        token_hash=security.token_hash(token),
        csrf_token_hash=security.token_hash(csrf_token),
        user_id=user.id,
        expires_at=issued_at + timedelta(seconds=settings.session_ttl_seconds),
        last_seen_at=issued_at,
        created_at=issued_at,
    )
    db.add(record)
    db.flush()
    return IssuedSession(record=record, token=token, csrf_token=csrf_token)


def revoke_user_sessions(db: Session, user_id: str, *, now: datetime | None = None) -> None:
    revoked_at = now or security.utc_now()
    db.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=revoked_at)
        .execution_options(synchronize_session="fetch")
    )


def revoke_current_session(db: Session, current: CurrentSession) -> None:
    if current.record.revoked_at is None:
        current.record.revoked_at = security.utc_now()
    db.commit()


def is_force_change_allowed(request: Request) -> bool:
    path = request.url.path
    api_prefix = "/api/v1"
    if path == api_prefix:
        path = ""
    elif path.startswith(api_prefix + "/"):
        path = path[len(api_prefix) :]
    return (request.method.upper(), path) in _FORCE_CHANGE_ALLOWED


def _reject_session(db: Session, record: AuthSession, now: datetime) -> None:
    if record.revoked_at is None:
        record.revoked_at = now
        db.commit()
    raise AuthError(401, "UNAUTHENTICATED", "Authentication required")


def get_current_session(
    request: Request,
    db: DatabaseDependency,
    settings: SettingsDependency,
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> CurrentSession:
    session_token = request.cookies.get(SESSION_COOKIE_NAME)
    if not session_token:
        raise AuthError(401, "UNAUTHENTICATED", "Authentication required")

    now = security.utc_now()
    record = db.scalar(
        select(AuthSession).where(AuthSession.token_hash == security.token_hash(session_token))
    )
    if record is None:
        raise AuthError(401, "UNAUTHENTICATED", "Authentication required")
    if record.revoked_at is not None or record.expires_at <= now:
        _reject_session(db, record, now)

    user = record.user
    if user.status != "ENABLED":
        _reject_session(db, record, now)
    if user.must_change_password and not is_force_change_allowed(request):
        raise AuthError(
            403,
            "FIRST_LOGIN_PASSWORD_CHANGE_REQUIRED",
            "Password change required before continuing",
        )

    key = security.auth_key(settings.auth_signing_secret)
    csrf_token = security.derive_session_csrf(session_token, key)
    if not security.hmac_compare_digest(
        security.token_hash(csrf_token), record.csrf_token_hash
    ):
        # 派生 CSRF 不匹配通常来自签名密钥轮换。只读请求不因此吊销会话，否则轮换后
        # 首个 GET 就会把全部会话打死且无法自愈；写请求仍按失效处理。
        if request.method.upper() in _WRITE_METHODS:
            _reject_session(db, record, now)
        raise AuthError(401, "UNAUTHENTICATED", "Authentication required")

    if request.method.upper() in _WRITE_METHODS:
        if not x_csrf_token:
            raise AuthError(403, "CSRF_TOKEN_MISSING", "X-CSRF-Token is required")
        if not security.hmac_compare_digest(x_csrf_token, csrf_token):
            raise AuthError(403, "CSRF_TOKEN_INVALID", "X-CSRF-Token is invalid or expired")

    # 结束一致性读快照后，再以独立新事务触碰 last_seen_at。同一会话的并发请求
    # （页面加载会并行发起多个 API 调用）会交错提交对同一行 last_seen_at 的更新；
    # 若在事务的 RR 快照内直接提交本次 ORM 更新，InnoDB 会以 1020
    # （Record has changed since last read）拒绝并让请求 500。
    # 先 commit 关闭快照，再以新事务的当前读更新该行，仅做行锁串行化。
    db.commit()
    db.execute(
        update(AuthSession).where(AuthSession.id == record.id).values(last_seen_at=now)
    )
    db.commit()
    return CurrentSession(record=record, user=user, csrf_token=csrf_token)
