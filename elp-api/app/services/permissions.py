"""P0-03A 权限并集与落地页计算的服务接口（API 设计 §3.1、§4.1、§6.2、§6.3）。

权限表和 `homePath` 口径由 P0-01A 的 `app.services.auth` 唯一持有。本模块只做包装再导出，
给登录、`GET /users/me` 以及后续所有授权判断提供同一个稳定入口，避免再维护第二套权限表造成漂移。
新增授权判断请通过这里的权限代码集合比较，不要用角色名替代权限代码。
"""

from __future__ import annotations

from collections.abc import Iterable

from app.services import auth as _permission_source

__all__ = ["home_path_for_permissions", "permissions_for_roles"]


def permissions_for_roles(role_codes: Iterable[str]) -> list[str]:
    """Return the ordered permission-code union of the given role codes.

    Unknown role codes grant nothing; the admin role does not implicitly grant learner
    permissions such as ``course:learn`` or ``review:create``.
    """
    return _permission_source.permissions_for_roles(role_codes)


def home_path_for_permissions(permissions: Iterable[str]) -> str:
    """Return the server-computed landing route for a permission-code set.

    Login and ``GET /users/me`` must call this same function so the frontend never has to
    derive the landing page from locally cached roles.
    """
    return _permission_source.home_path_for_permissions(permissions)
