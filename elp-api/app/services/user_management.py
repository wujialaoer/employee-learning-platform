"""P1-05 用户与账号管理服务（API 设计 §15）。

所有写操作都在一个事务内完成。角色与状态变更先按主键顺序锁定全部启用管理员，再锁定目标
用户，避免并发移除角色或停用最后一个管理员；资料更新与密码重置只锁定目标用户。角色变更、
停用和密码重置复用 ``revoke_user_sessions``，操作日志只记录脱敏前后的业务字段。
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any, NoReturn, cast
from uuid import uuid4

from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import security
from app.models.role import Role, user_roles
from app.models.user import User
from app.schemas.user_management import (
    ROLE_CODES,
    AssignRolesRequest,
    CreateUserRequest,
    ManagedUserData,
    ManagedUserDetailData,
    ManagedUserListData,
    ManagedUserListQuery,
    OperationLogData,
    OperationLogListData,
    OperationLogQuery,
    PasswordResetData,
    ResetUserPasswordRequest,
    RoleListData,
    UpdateManagedUserRequest,
    UpdateUserStatusRequest,
)
from app.services.auth import build_user_data
from app.services.idempotency import (
    replay,
    request_fingerprint,
    require_idempotency_key,
    store,
)
from app.services.media_cleanup import write_operation_log
from app.services.password import hash_password, password_policy_error
from app.services.permissions import permissions_for_roles
from app.services.session import AuthError, CurrentSession, revoke_user_sessions

RECENT_OPERATION_LIMIT = 5


def require_user_manage(current: CurrentSession) -> None:
    granted = permissions_for_roles(role.code for role in current.user.roles)
    if "user:manage" not in granted:
        raise AuthError(403, "FORBIDDEN", "Missing required permission: user:manage")


def list_roles(db: Session, current: CurrentSession) -> RoleListData:
    require_user_manage(current)
    rows = db.scalars(select(Role).where(Role.code.in_(ROLE_CODES))).all()
    by_code = {role.code: role for role in rows}
    return RoleListData(items=[{"code": code, "name": by_code[code].name} for code in ROLE_CODES])


def list_users(
    db: Session, current: CurrentSession, query: ManagedUserListQuery
) -> ManagedUserListData:
    require_user_manage(current)
    conditions = _user_list_conditions(query)
    count_stmt = select(func.count()).select_from(User).where(*conditions)
    total = int(db.scalar(count_stmt) or 0)
    stmt = (
        select(User)
        .where(*conditions)
        .order_by(User.created_at.desc(), User.id.desc())
        .limit(query.pageSize)
        .offset((query.page - 1) * query.pageSize)
    )
    users = db.scalars(stmt).all()
    return ManagedUserListData(
        items=[_managed_user_data(user) for user in users],
        total=total,
        page=query.page,
        pageSize=query.pageSize,
        totalPages=(total + query.pageSize - 1) // query.pageSize if total else 0,
    )


def get_user(db: Session, current: CurrentSession, user_id: str) -> ManagedUserDetailData:
    require_user_manage(current)
    user = _load_user(db, user_id)
    logs, _ = _operation_logs(db, user_id, page=1, page_size=RECENT_OPERATION_LIMIT)
    detail = _managed_user_data(user).model_dump()
    return ManagedUserDetailData.model_validate({**detail, "recentOperations": logs})


def create_user(
    db: Session,
    current: CurrentSession,
    payload: CreateUserRequest,
    request_id: str,
) -> ManagedUserData:
    require_user_manage(current)
    username = payload.username.strip()
    _validate_password(payload.temporaryPassword)
    _ensure_username_available(db, username)
    roles = _load_roles(db, payload.roleCodes)
    now = security.utc_now()
    user = User(
        id=str(uuid4()),
        username=username,
        password_hash=hash_password(payload.temporaryPassword),
        display_name=payload.displayName,
        status="ENABLED",
        must_change_password=True,
        version=0,
        created_at=now,
        updated_at=now,
        roles=roles,
    )
    db.add(user)
    try:
        db.flush()
        _write_log(
            db,
            current,
            user,
            "USER_CREATE",
            {
                "before": {},
                "after": {
                    "username": user.username,
                    "displayName": user.display_name,
                    "roleCodes": _role_codes(db, user.id),
                    "status": user.status,
                    "mustChangePassword": True,
                },
            },
            request_id,
        )
        data = _managed_user_data(user)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        _raise_create_error(exc)
    return data


def update_user(
    db: Session,
    current: CurrentSession,
    user_id: str,
    payload: UpdateManagedUserRequest,
    request_id: str,
) -> ManagedUserData:
    require_user_manage(current)
    user = _load_user(db, user_id, for_update=True)
    _require_version(user, payload.version)
    before = user.display_name
    user.display_name = payload.displayName
    user.version += 1
    user.updated_at = security.utc_now()
    db.flush()
    _write_log(
        db,
        current,
        user,
        "USER_PROFILE_UPDATE",
        {"before": {"displayName": before}, "after": {"displayName": user.display_name}},
        request_id,
    )
    data = _managed_user_data(user)
    db.commit()
    return data


def assign_roles(
    db: Session,
    current: CurrentSession,
    user_id: str,
    payload: AssignRolesRequest,
    request_id: str,
) -> ManagedUserData:
    require_user_manage(current)
    enabled_admins = _lock_enabled_admins(db)
    user = _load_user(db, user_id, for_update=True)
    _require_version(user, payload.version)
    before = _role_codes(db, user.id)
    after = sorted(payload.roleCodes)
    if (
        user.status == "ENABLED"
        and "admin" in before
        and "admin" not in after
        and len(enabled_admins) <= 1
    ):
        raise _last_admin_error()

    user.roles = _load_roles(db, payload.roleCodes)
    user.version += 1
    user.updated_at = security.utc_now()
    db.flush()
    revoke_user_sessions(db, user.id)
    _write_log(
        db,
        current,
        user,
        "USER_ROLE_UPDATE",
        {"before": {"roleCodes": before}, "after": {"roleCodes": after}},
        request_id,
    )
    data = _managed_user_data(user)
    db.commit()
    return data


def update_user_status(
    db: Session,
    current: CurrentSession,
    user_id: str,
    payload: UpdateUserStatusRequest,
    request_id: str,
) -> ManagedUserData:
    require_user_manage(current)
    enabled_admins = _lock_enabled_admins(db)
    user = _load_user(db, user_id, for_update=True)
    _require_version(user, payload.version)
    if payload.status == "DISABLED" and user.id == current.user.id:
        raise AuthError(
            409,
            "INVALID_STATE_TRANSITION",
            "Administrators cannot disable their own account",
        )
    if user.status == payload.status:
        raise AuthError(
            409,
            "INVALID_STATE_TRANSITION",
            "Account is already in the requested status",
        )
    before = user.status
    is_enabled_admin = before == "ENABLED" and "admin" in _role_codes(db, user.id)
    if payload.status == "DISABLED" and is_enabled_admin and len(enabled_admins) <= 1:
        raise _last_admin_error()

    user.status = payload.status
    user.version += 1
    user.updated_at = security.utc_now()
    db.flush()
    if payload.status == "DISABLED":
        revoke_user_sessions(db, user.id)
    action = "USER_DISABLE" if payload.status == "DISABLED" else "USER_ENABLE"
    after: dict[str, object] = {"status": payload.status}
    if payload.reason:
        after["reason"] = payload.reason
    _write_log(
        db,
        current,
        user,
        action,
        {"before": {"status": before}, "after": after},
        request_id,
    )
    data = _managed_user_data(user)
    db.commit()
    return data


def reset_user_password(
    db: Session,
    current: CurrentSession,
    user_id: str,
    payload: ResetUserPasswordRequest,
    idempotency_key: str | None,
    request_id: str,
) -> PasswordResetData:
    require_user_manage(current)
    key = require_idempotency_key(idempotency_key)
    path = f"/admin/users/{user_id}/password-reset"
    fingerprint = request_fingerprint({"temporaryPassword": payload.temporaryPassword})
    user = _load_user(db, user_id, for_update=True)
    replayed = replay(
        db,
        user_id=current.user.id,
        path=path,
        key=key,
        fingerprint=fingerprint,
    )
    if replayed is not None:
        return PasswordResetData.model_validate(replayed["data"])

    _validate_password(payload.temporaryPassword)
    before_must_change = user.must_change_password
    user.password_hash = hash_password(payload.temporaryPassword)
    user.must_change_password = True
    user.version += 1
    user.updated_at = security.utc_now()
    db.flush()
    revoke_user_sessions(db, user.id)
    _write_log(
        db,
        current,
        user,
        "USER_PASSWORD_RESET",
        {
            "before": {"mustChangePassword": before_must_change},
            "after": {"mustChangePassword": True},
        },
        request_id,
    )
    data = PasswordResetData()
    store(
        db,
        user_id=current.user.id,
        path=path,
        key=key,
        fingerprint=fingerprint,
        response_snapshot={"data": data.model_dump(mode="json"), "httpStatus": 200},
    )
    db.commit()
    return data


def list_operation_logs(
    db: Session,
    current: CurrentSession,
    user_id: str,
    query: OperationLogQuery,
) -> OperationLogListData:
    require_user_manage(current)
    _load_user(db, user_id)
    items, total = _operation_logs(db, user_id, page=query.page, page_size=query.pageSize)
    return OperationLogListData(
        items=items,
        total=total,
        page=query.page,
        pageSize=query.pageSize,
        totalPages=(total + query.pageSize - 1) // query.pageSize if total else 0,
    )


def _user_list_conditions(query: ManagedUserListQuery) -> list[Any]:
    conditions: list[Any] = []
    if query.keyword:
        escaped = query.keyword.replace("!", "!!").replace("%", "!%").replace("_", "!_")
        pattern = f"%{escaped}%"
        conditions.append(
            or_(
                func.lower(User.username).like(pattern, escape="!"),
                func.lower(User.display_name).like(pattern, escape="!"),
            )
        )
    if query.roleCode is not None:
        conditions.append(User.roles.any(Role.code == query.roleCode))
    if query.status is not None:
        conditions.append(User.status == query.status)
    return conditions


def _managed_user_data(user: User) -> ManagedUserData:
    base = build_user_data(user).model_dump()
    return ManagedUserData.model_validate(
        {
            **base,
            "createdAt": security.as_api_datetime(user.created_at),
            "lastLoginAt": (
                security.as_api_datetime(user.last_login_at)
                if user.last_login_at is not None
                else None
            ),
        }
    )


def _load_user(db: Session, user_id: str, *, for_update: bool = False) -> User:
    stmt = select(User).where(User.id == user_id)
    if for_update:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    user = db.scalar(stmt)
    if user is None:
        raise AuthError(404, "NOT_FOUND", "User not found")
    return user


def _lock_enabled_admins(db: Session) -> list[User]:
    """Serialize admin-set changes, then lock every enabled administrator by primary key.

    The fixed ``admin`` role row is a stable guard row. Waiting on it before reading the user
    set prevents MariaDB error 1020 when two transactions concurrently change the last two
    administrators; the user row locks still protect the actual invariant.
    """
    guard = db.scalar(select(Role).where(Role.code == "admin").with_for_update())
    if guard is None:
        raise AuthError(500, "INTERNAL_ERROR", "Role configuration is incomplete")
    stmt = (
        select(User)
        .where(User.status == "ENABLED", User.roles.any(Role.code == "admin"))
        .order_by(User.id.asc())
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return list(db.scalars(stmt))


def _load_roles(db: Session, role_codes: Sequence[str]) -> list[Role]:
    rows = db.scalars(select(Role).where(Role.code.in_(role_codes))).all()
    by_code = {role.code: role for role in rows}
    if set(by_code) != set(role_codes):
        raise AuthError(500, "INTERNAL_ERROR", "Role configuration is incomplete")
    return [by_code[code] for code in ROLE_CODES if code in by_code]


def _role_codes(db: Session, user_id: str) -> list[str]:
    stmt = (
        select(Role.code)
        .join(user_roles, user_roles.c.role_id == Role.id)
        .where(user_roles.c.user_id == user_id)
    )
    return sorted(str(code) for code in db.scalars(stmt))


def _require_version(user: User, expected: int) -> None:
    if int(user.version) != expected:
        raise AuthError(
            409,
            "VERSION_CONFLICT",
            "User has been modified",
            data={"version": int(user.version)},
        )


def _last_admin_error() -> AuthError:
    return AuthError(
        409,
        "INVALID_STATE_TRANSITION",
        "At least one enabled administrator must remain",
    )


def _validate_password(password: str) -> None:
    message = password_policy_error(password)
    if message is not None:
        raise AuthError(
            400,
            "VALIDATION_ERROR",
            "Request validation failed",
            errors=(("temporaryPassword", message),),
        )


def _ensure_username_available(db: Session, username: str) -> None:
    existing = db.scalar(
        select(User.id).where(func.lower(User.username) == username.casefold()).limit(1)
    )
    if existing is not None:
        raise _duplicate_username_error()


def _duplicate_username_error() -> AuthError:
    return AuthError(
        400,
        "VALIDATION_ERROR",
        "Request validation failed",
        errors=(("username", "Username already exists"),),
    )


def _raise_create_error(exc: IntegrityError) -> NoReturn:
    original = getattr(exc, "orig", exc)
    args = tuple(getattr(original, "args", ()) or ())
    message = str(args[-1]) if args else str(original)
    if args and str(args[0]) in {"1062", "23000"} and "uk_users_username" in message:
        raise _duplicate_username_error() from exc
    raise exc


def _write_log(
    db: Session,
    current: CurrentSession,
    target: User,
    action: str,
    detail: dict[str, object],
    request_id: str,
) -> None:
    write_operation_log(
        db,
        operator_id=current.user.id,
        action=action,
        target_type="user",
        target_id=target.id,
        detail=detail,
        request_id=request_id,
    )


def _operation_logs(
    db: Session,
    user_id: str,
    *,
    page: int,
    page_size: int,
) -> tuple[list[OperationLogData], int]:
    params: dict[str, object] = {"user_id": user_id}
    total = int(
        db.scalar(
            text(
                "SELECT COUNT(*) FROM operation_logs"
                " WHERE target_type = 'user' AND target_id = :user_id"
            ),
            params,
        )
        or 0
    )
    params.update({"limit": page_size, "offset": (page - 1) * page_size})
    rows = db.execute(
        text(
            "SELECT log.id, operator.id AS operator_id, operator.display_name"
            " AS operator_display_name, target.id AS target_id, target.display_name"
            " AS target_display_name, log.action, log.detail_json, log.created_at"
            " FROM operation_logs log"
            " JOIN users operator ON operator.id = log.operator_id"
            " JOIN users target ON target.id = log.target_id"
            " WHERE log.target_type = 'user' AND log.target_id = :user_id"
            " ORDER BY log.created_at DESC, log.id DESC"
            " LIMIT :limit OFFSET :offset"
        ),
        params,
    ).mappings()
    items = [
        OperationLogData(
            id=str(row["id"]),
            operator={
                "id": str(row["operator_id"]),
                "displayName": str(row["operator_display_name"]),
            },
            targetUser={
                "id": str(row["target_id"]),
                "displayName": str(row["target_display_name"]),
            },
            action=str(row["action"]),
            detail=_log_detail(row["detail_json"]),
            createdAt=security.as_api_datetime(cast(datetime, row["created_at"])),
        )
        for row in rows
    ]
    return items, total


def _log_detail(value: object) -> dict[str, Any]:
    if isinstance(value, str):
        parsed: object = json.loads(value)
    else:
        parsed = value
    if isinstance(parsed, Mapping):
        return {str(key): item for key, item in parsed.items()}
    return {}
