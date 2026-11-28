"""P0-03A 个人资料契约模型（API 设计 §5.1、§6.1、§6.3）。

`GET /users/me` 返回 5.1 用户模型外加会话恢复字段；`PATCH /users/me` 只接受显示名称与乐观锁版本，
用户名、角色、账号状态、密码和创建时间不允许自助修改。所有模型都不输出密码、密码哈希、
会话 ID 或 HttpOnly Cookie 内容。
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.auth import UserData

DISPLAY_NAME_MIN_LENGTH = 1
DISPLAY_NAME_MAX_LENGTH = 64


class UserProfileData(UserData):
    """5.1 用户模型：`UserData` 字段加创建时间，用于个人资料读取与更新响应。"""

    createdAt: datetime


class CurrentUserData(UserProfileData):
    """`GET /users/me` 的 `data`：用户模型加 `csrfToken`、`sessionExpiresAt`、`homePath`。"""

    csrfToken: str
    sessionExpiresAt: datetime
    homePath: str


class UpdateProfileRequest(BaseModel):
    """`PATCH /users/me` 请求体：只允许修改显示名称，必须携带当前 `version`。"""

    model_config = ConfigDict(extra="forbid")

    displayName: str = Field(
        min_length=DISPLAY_NAME_MIN_LENGTH,
        max_length=DISPLAY_NAME_MAX_LENGTH,
    )
    version: int = Field(ge=0)

    @field_validator("displayName", mode="before")
    @classmethod
    def normalize_display_name(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class VersionConflictData(BaseModel):
    """`409 VERSION_CONFLICT` 的 `data`：只返回服务端最新 `version`，供前端重载后再次确认。"""

    version: int
