"""当前用户只读会话契约模型（API 设计 §5.1、§6.1、§6.3）。"""

from datetime import datetime

from app.schemas.auth import UserData


class UserProfileData(UserData):
    """5.1 用户模型：`UserData` 字段加创建时间。"""

    createdAt: datetime


class CurrentUserData(UserProfileData):
    """`GET /users/me` 的 `data`：用户模型加 `csrfToken`、`sessionExpiresAt`、`homePath`。"""

    csrfToken: str
    sessionExpiresAt: datetime
    homePath: str
