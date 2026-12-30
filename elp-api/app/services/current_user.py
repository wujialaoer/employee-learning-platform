"""当前登录用户只读会话信息服务（仅支撑 ``GET /users/me``，不提供个人资料修改）。"""

from __future__ import annotations

from app.core import security
from app.models.user import User
from app.schemas.auth import UserData
from app.schemas.users import CurrentUserData, UserProfileData
from app.services.auth import build_user_data
from app.services.permissions import home_path_for_permissions
from app.services.session import CurrentSession


def current_user_profile(user: User) -> UserProfileData:
    """Build the read-only user model, reusing the ``build_user_data`` field mapping."""
    base: UserData = build_user_data(user)
    return UserProfileData.model_validate(
        {**base.model_dump(), "createdAt": security.as_api_datetime(user.created_at)}
    )


def current_user_data(current: CurrentSession) -> CurrentUserData:
    """Build the ``GET /users/me`` payload without rotating the session or CSRF token."""
    profile = current_user_profile(current.user)
    return CurrentUserData.model_validate(
        {
            **profile.model_dump(),
            "csrfToken": current.csrf_token,
            "sessionExpiresAt": security.as_api_datetime(current.record.expires_at),
            "homePath": home_path_for_permissions(profile.permissions),
        }
    )
