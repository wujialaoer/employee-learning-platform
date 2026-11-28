from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AuthRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LoginRequest(AuthRequest):
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=1, max_length=255)

    @field_validator("username")
    @classmethod
    def normalize_username(cls, value: str) -> str:
        return value.strip()


class ChangePasswordRequest(AuthRequest):
    currentPassword: str = Field(min_length=1, max_length=255)
    newPassword: str = Field(min_length=8, max_length=64)


class RoleData(BaseModel):
    code: str
    name: str


class UserData(BaseModel):
    id: str
    username: str
    displayName: str
    status: Literal["ENABLED", "DISABLED"]
    roles: list[RoleData]
    permissions: list[str]
    mustChangePassword: bool
    version: int


class CsrfData(BaseModel):
    csrfToken: str
    expiresAt: datetime


class LoginData(BaseModel):
    user: UserData
    csrfToken: str
    sessionExpiresAt: datetime
    homePath: str


class PasswordChangeData(BaseModel):
    csrfToken: str
    sessionExpiresAt: datetime
    mustChangePassword: Literal[False] = False


class LogoutData(BaseModel):
    loggedOut: Literal[True] = True
