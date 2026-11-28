"""P1-05 用户与账号管理契约模型（API 设计 §15）。"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.users import DISPLAY_NAME_MAX_LENGTH, DISPLAY_NAME_MIN_LENGTH, UserProfileData

ROLE_CODES = ("admin", "lecturer", "employee")
RoleCode = Literal["admin", "lecturer", "employee"]
UserStatus = Literal["ENABLED", "DISABLED"]


class UserManagementRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateUserRequest(UserManagementRequest):
    username: str = Field(min_length=3, max_length=50)
    displayName: str = Field(min_length=DISPLAY_NAME_MIN_LENGTH, max_length=DISPLAY_NAME_MAX_LENGTH)
    roleCodes: list[RoleCode] = Field(min_length=1)
    temporaryPassword: str = Field(min_length=8, max_length=64)

    @field_validator("username", "displayName", mode="before")
    @classmethod
    def normalize_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("roleCodes")
    @classmethod
    def reject_duplicate_roles(cls, value: list[RoleCode]) -> list[RoleCode]:
        if len(value) != len(set(value)):
            raise ValueError("roleCodes must not contain duplicates")
        return value


class UpdateManagedUserRequest(UserManagementRequest):
    displayName: str = Field(min_length=DISPLAY_NAME_MIN_LENGTH, max_length=DISPLAY_NAME_MAX_LENGTH)
    version: int = Field(ge=0)

    @field_validator("displayName", mode="before")
    @classmethod
    def normalize_display_name(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class AssignRolesRequest(UserManagementRequest):
    roleCodes: list[RoleCode] = Field(min_length=1)
    version: int = Field(ge=0)

    @field_validator("roleCodes")
    @classmethod
    def reject_duplicate_roles(cls, value: list[RoleCode]) -> list[RoleCode]:
        if len(value) != len(set(value)):
            raise ValueError("roleCodes must not contain duplicates")
        return value


class UpdateUserStatusRequest(UserManagementRequest):
    status: UserStatus
    reason: str | None = Field(default=None, max_length=1000)
    version: int = Field(ge=0)

    @field_validator("reason", mode="before")
    @classmethod
    def normalize_reason(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class ResetUserPasswordRequest(UserManagementRequest):
    temporaryPassword: str = Field(min_length=8, max_length=64)


class ManagedUserListQuery(BaseModel):
    keyword: str | None = Field(default=None, max_length=100)
    roleCode: RoleCode | None = None
    status: UserStatus | None = None
    page: int = Field(default=1, ge=1)
    pageSize: int = Field(default=20, ge=1, le=100)


class OperationLogQuery(BaseModel):
    page: int = Field(default=1, ge=1)
    pageSize: int = Field(default=20, ge=1, le=100)


class RoleListData(BaseModel):
    items: list[dict[str, str]]


class ManagedUserData(UserProfileData):
    lastLoginAt: datetime | None = None


class UserReference(BaseModel):
    id: str
    displayName: str


class OperationLogData(BaseModel):
    id: str
    operator: UserReference
    targetUser: UserReference
    action: str
    detail: dict[str, Any]
    createdAt: datetime


class ManagedUserListData(BaseModel):
    items: list[ManagedUserData]
    total: int
    page: int
    pageSize: int
    totalPages: int


class ManagedUserDetailData(ManagedUserData):
    recentOperations: list[OperationLogData]


class OperationLogListData(BaseModel):
    items: list[OperationLogData]
    total: int
    page: int
    pageSize: int
    totalPages: int


class PasswordResetData(BaseModel):
    reset: Literal[True] = True
