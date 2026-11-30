"""P0-03A 个人资料服务（API 设计 §5.1、§6.3）。

职责边界：
- 用户模型序列化只复用 P0-01A 的 ``build_user_data``，本模块不重新映射字段；
- ``homePath`` 只调用 ``app.services.permissions``，与登录响应同一口径；
- 显示名称更新在服务端锁定当前用户行后比较乐观锁 ``version``，只写 ``display_name`` 与
  ``version``，不改用户名、角色、状态和密码，也不轮换会话。
"""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import security
from app.models.user import User
from app.schemas.auth import UserData
from app.schemas.users import (
    DISPLAY_NAME_MAX_LENGTH,
    DISPLAY_NAME_MIN_LENGTH,
    CurrentUserData,
    UpdateProfileRequest,
    UserProfileData,
    VersionConflictData,
)
from app.services.auth import build_user_data
from app.services.permissions import home_path_for_permissions
from app.services.session import AuthError, CurrentSession

logger = logging.getLogger(__name__)


def profile_data(user: User) -> UserProfileData:
    """Build the 5.1 user model, reusing the P0-01A ``build_user_data`` field mapping."""
    base: UserData = build_user_data(user)
    return UserProfileData.model_validate(
        {**base.model_dump(), "createdAt": security.as_api_datetime(user.created_at)}
    )


def current_user_data(current: CurrentSession) -> CurrentUserData:
    """Build the ``GET /users/me`` payload without rotating the session or CSRF token."""
    profile = profile_data(current.user)
    return CurrentUserData.model_validate(
        {
            **profile.model_dump(),
            "csrfToken": current.csrf_token,
            "sessionExpiresAt": security.as_api_datetime(current.record.expires_at),
            "homePath": home_path_for_permissions(profile.permissions),
        }
    )


class ProfileService:
    """Transactional self-service profile updates."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def update_display_name(self, current: CurrentSession, payload: UpdateProfileRequest) -> User:
        display_name = _validated_display_name(payload.displayName)
        user = _lock_current_user(self.db, current)
        if user.version != payload.version:
            raise AuthError(
                409,
                "VERSION_CONFLICT",
                "User profile has been modified",
                data=VersionConflictData(version=user.version).model_dump(),
            )

        user.display_name = display_name
        user.version += 1
        self.db.commit()
        logger.info(
            "profile_updated",
            extra={
                "actorId": user.id,
                "action": "PROFILE_UPDATE",
                "resourceType": "USER",
                "resourceId": user.id,
                "result": "SUCCESS",
                "version": user.version,
            },
        )
        return user


def _lock_current_user(db: Session, current: CurrentSession) -> User:
    """Reload the current user with a row lock so the version check and write share a
    transaction; a disabled or concurrently removed account must not write anything."""
    user = db.scalar(
        select(User)
        .where(User.id == current.user.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if user is None or user.status != "ENABLED":
        raise AuthError(401, "UNAUTHENTICATED", "Authentication required")
    return user


def _validated_display_name(value: str) -> str:
    """Defense-in-depth check behind the request schema, so a bad body never reaches the lock."""
    normalized = value.strip()
    if not DISPLAY_NAME_MIN_LENGTH <= len(normalized) <= DISPLAY_NAME_MAX_LENGTH:
        raise AuthError(
            400,
            "VALIDATION_ERROR",
            "Display name must be between 1 and 64 characters",
            errors=(
                (
                    "displayName",
                    f"Display name must be between {DISPLAY_NAME_MIN_LENGTH} "
                    f"and {DISPLAY_NAME_MAX_LENGTH} characters",
                ),
            ),
        )
    return normalized
