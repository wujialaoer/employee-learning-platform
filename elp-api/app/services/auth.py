from __future__ import annotations

import contextlib
import logging
import math
import secrets
import threading
import time
from collections import OrderedDict, deque
from collections.abc import Iterable
from typing import Literal, cast

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import security
from app.core.config import Settings
from app.models.session import AuthSession
from app.models.user import User
from app.schemas.auth import ChangePasswordRequest, LoginData, LoginRequest, RoleData, UserData
from app.services.password import hash_password, password_policy_error, verify_password
from app.services.session import (
    AuthError,
    CurrentSession,
    IssuedSession,
    create_session,
    revoke_current_session,
    revoke_user_sessions,
)

LOGIN_RATE_LIMIT_ATTEMPTS = 5
LOGIN_RATE_LIMIT_IP_ATTEMPTS = 60
LOGIN_RATE_LIMIT_WINDOW_SECONDS = 300
RATE_LIMIT_MAX_ENTRIES = 10_000

logger = logging.getLogger(__name__)

_PERMISSION_ORDER = (
    "profile:self",
    "course:learn",
    "review:create",
    "course:create",
    "course:manage:own",
    "course:manage:all",
    "course:audit",
    "course:reply:own",
    "category:manage",
    "review:moderate",
    "stats:own-courses",
    "stats:all",
)
_ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "admin": frozenset(
        {
            "profile:self",
            "course:create",
            "course:manage:all",
            "course:audit",
            "category:manage",
            "review:moderate",
            "stats:own-courses",
            "stats:all",
        }
    ),
    "lecturer": frozenset(
        {
            "profile:self",
            "course:learn",
            "review:create",
            "course:create",
            "course:manage:own",
            "course:reply:own",
            "stats:own-courses",
        }
    ),
    "employee": frozenset({"profile:self", "course:learn", "review:create"}),
}

# Equalize the work for unknown usernames without persisting a real credential.
_DUMMY_PASSWORD_HASH = hash_password(secrets.token_urlsafe(32))


class LoginRateLimiter:
    """Process-local account and IP limiter for the current single-worker baseline.

    Separates account-level (default 5/300s) and IP-level (default 60/300s) limits
    so a single employee mistyping a password behind a corporate NAT does not lock out
    other employees sharing the same egress IP, while bounding map size via LRU eviction.
    """

    def __init__(
        self,
        *,
        max_attempts: int = LOGIN_RATE_LIMIT_ATTEMPTS,
        max_ip_attempts: int = LOGIN_RATE_LIMIT_IP_ATTEMPTS,
        window_seconds: int = LOGIN_RATE_LIMIT_WINDOW_SECONDS,
        max_entries: int = RATE_LIMIT_MAX_ENTRIES,
    ) -> None:
        self._max_account_attempts = max_attempts
        self._max_ip_attempts = max_ip_attempts
        self._window_seconds = window_seconds
        self._max_entries = max_entries
        self._attempts: OrderedDict[str, deque[float]] = OrderedDict()
        self._lock = threading.Lock()

    def check(self, username: str, client_ip: str) -> int | None:
        checked_at = time.monotonic()
        checks = (
            (f"account:{username.casefold()}", self._max_account_attempts),
            (f"ip:{client_ip}", self._max_ip_attempts),
        )
        with self._lock:
            self._purge(checked_at)
            blocked_until = 0.0
            for key, limit in checks:
                attempts = self._attempts.get(key)
                if attempts is not None:
                    while attempts and attempts[0] <= checked_at - self._window_seconds:
                        attempts.popleft()
                    if not attempts:
                        del self._attempts[key]
                        attempts = None
                if attempts is not None and len(attempts) >= limit:
                    blocked_until = max(blocked_until, attempts[0] + self._window_seconds)
            if blocked_until:
                return max(1, math.ceil(blocked_until - checked_at))
            for key, _ in checks:
                attempts = self._attempts.get(key)
                if attempts is None:
                    while len(self._attempts) >= self._max_entries:
                        self._attempts.popitem(last=False)
                    attempts = deque()
                    self._attempts[key] = attempts
                else:
                    self._attempts.move_to_end(key)
                attempts.append(checked_at)
        return None

    def record_success(self, username: str, client_ip: str) -> None:
        """成功登录不计入爆破窗口：弹出账号与 IP 键上最近一次尝试。

        避免正常重登与 NAT 多用户场景把成功登录累计成锁定，同时保留失败计数
        （弹出的是最近一次 check 记录，近似本次请求；并发登录误差有界）。
        """
        with self._lock:
            for key in (f"account:{username.casefold()}", f"ip:{client_ip}"):
                attempts = self._attempts.get(key)
                if attempts:
                    # 弹出最近一次 check 记录（近似本次成功请求）；空 deque 防御用 suppress。
                    with contextlib.suppress(IndexError):
                        attempts.pop()
                    if not attempts:
                        del self._attempts[key]

    def clear(self) -> None:
        with self._lock:
            self._attempts.clear()

    def _purge(self, checked_at: float) -> None:
        cutoff = checked_at - self._window_seconds
        empty_keys = []
        for key, attempts in self._attempts.items():
            while attempts and attempts[0] <= cutoff:
                attempts.popleft()
            if not attempts:
                empty_keys.append(key)
        for key in empty_keys:
            del self._attempts[key]


login_rate_limiter = LoginRateLimiter()
password_rate_limiter = LoginRateLimiter()


def permissions_for_roles(role_codes: Iterable[str]) -> list[str]:
    granted: set[str] = set()
    for code in role_codes:
        granted.update(_ROLE_PERMISSIONS.get(code, ()))
    return [permission for permission in _PERMISSION_ORDER if permission in granted]


def home_path_for_permissions(permissions: Iterable[str]) -> str:
    granted = set(permissions)
    if "course:audit" in granted or "stats:all" in granted:
        return "/admin/dashboard"
    if "course:manage:own" in granted:
        return "/lecturer/dashboard"
    if "course:learn" in granted:
        return "/employee/dashboard"
    return "/403"


def build_user_data(user: User) -> UserData:
    roles = sorted(
        (RoleData(code=role.code, name=role.name) for role in user.roles),
        key=lambda role: role.code,
    )
    return UserData(
        id=user.id,
        username=user.username,
        displayName=user.display_name,
        status=cast(Literal["ENABLED", "DISABLED"], user.status),
        roles=roles,
        permissions=permissions_for_roles(role.code for role in roles),
        mustChangePassword=user.must_change_password,
        version=user.version,
    )


class AuthService:
    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.key = security.auth_key(settings.auth_signing_secret)

    def login(
        self,
        payload: LoginRequest,
        *,
        client_ip: str,
        header_token: str | None,
        cookie_token: str | None,
    ) -> IssuedSession:
        if not header_token:
            raise AuthError(403, "CSRF_TOKEN_MISSING", "X-CSRF-Token is required")
        if not security.validate_pre_csrf_binding(header_token, cookie_token, self.key):
            raise AuthError(403, "CSRF_TOKEN_INVALID", "CSRF token is invalid or expired")

        retry_after = login_rate_limiter.check(payload.username, client_ip)
        if retry_after is not None:
            raise AuthError(
                429,
                "RATE_LIMITED",
                "Too many login attempts",
                headers={"Retry-After": str(retry_after)},
            )

        # 预登录 Token 一次性使用：在进入凭据校验前消费，避免同一 Token 在有效期内
        # 对任意账号反复尝试（跨账号密码喷洒）。前端每次提交登录都会重新取得 Token。
        if not security.consume_pre_csrf(header_token, self.key):
            raise AuthError(403, "CSRF_TOKEN_INVALID", "CSRF token has already been used")

        user = self.db.scalar(select(User).where(User.username == payload.username))
        if user is None:
            verify_password(payload.password, _DUMMY_PASSWORD_HASH)
            raise AuthError(401, "INVALID_CREDENTIALS", "Invalid username or password")

        verified_hash = user.password_hash
        if not verify_password(payload.password, verified_hash):
            raise AuthError(401, "INVALID_CREDENTIALS", "Invalid username or password")

        # Argon2 校验不持有用户行锁；锁内仅复核哈希与状态，避免慢校验阻塞资料/角色写入。
        user = self.db.scalar(
            select(User)
            .where(User.id == user.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if user is None or user.password_hash != verified_hash:
            raise AuthError(401, "INVALID_CREDENTIALS", "Invalid username or password")
        if user.status != "ENABLED":
            raise AuthError(403, "ACCOUNT_DISABLED", "Account is disabled")

        login_rate_limiter.record_success(payload.username, client_ip)
        now = security.utc_now()
        user.last_login_at = now
        issued = create_session(self.db, user, self.settings, now=now)
        self.db.commit()
        logger.info(
            "login_succeeded",
            extra={"actorId": user.id, "action": "LOGIN", "result": "SUCCESS"},
        )
        return issued

    def logout(self, current: CurrentSession) -> None:
        revoke_current_session(self.db, current)
        logger.info(
            "logout_succeeded",
            extra={"actorId": current.user.id, "action": "LOGOUT", "result": "SUCCESS"},
        )

    def change_password(
        self,
        current: CurrentSession,
        payload: ChangePasswordRequest,
        *,
        client_ip: str,
    ) -> IssuedSession:
        retry_after = password_rate_limiter.check(current.user.username, client_ip)
        if retry_after is not None:
            raise AuthError(
                429,
                "RATE_LIMITED",
                "Too many password change attempts",
                headers={"Retry-After": str(retry_after)},
            )
        policy_error = password_policy_error(payload.newPassword)
        if policy_error is not None:
            raise AuthError(
                400,
                "VALIDATION_ERROR",
                "Password does not meet the password policy",
                errors=(("newPassword", policy_error),),
            )
        now = security.utc_now()
        user = self.db.scalar(
            select(User).where(User.id == current.user.id).with_for_update()
        )
        if user is None or user.status != "ENABLED":
            raise AuthError(401, "UNAUTHENTICATED", "Authentication required")
        session_record = self.db.scalar(
            select(AuthSession)
            .where(
                AuthSession.id == current.record.id,
                AuthSession.revoked_at.is_(None),
                AuthSession.expires_at > now,
            )
            .execution_options(populate_existing=True)
        )
        if session_record is None:
            raise AuthError(401, "UNAUTHENTICATED", "Authentication required")
        if not verify_password(payload.currentPassword, user.password_hash):
            raise AuthError(
                400,
                "VALIDATION_ERROR",
                "Current password is incorrect",
                errors=(("currentPassword", "Current password is incorrect"),),
            )
        if payload.currentPassword == payload.newPassword:
            raise AuthError(
                400,
                "VALIDATION_ERROR",
                "New password must be different from the current password",
                errors=(
                    (
                        "newPassword",
                        "New password must be different from the current password",
                    ),
                ),
            )

        new_hash = hash_password(payload.newPassword)
        revoke_user_sessions(self.db, user.id, now=now)
        user.password_hash = new_hash
        user.must_change_password = False
        user.version += 1
        issued = create_session(self.db, user, self.settings, now=now)
        self.db.commit()
        password_rate_limiter.record_success(current.user.username, client_ip)
        logger.info(
            "password_change_succeeded",
            extra={"actorId": user.id, "action": "PASSWORD_CHANGE", "result": "SUCCESS"},
        )
        return issued

    def login_data(self, issued: IssuedSession) -> LoginData:
        user = build_user_data(issued.record.user)
        return LoginData(
            user=user,
            csrfToken=issued.csrf_token,
            sessionExpiresAt=security.as_api_datetime(issued.record.expires_at),
            homePath=home_path_for_permissions(user.permissions),
        )
