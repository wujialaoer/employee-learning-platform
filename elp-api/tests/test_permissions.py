"""P0-03A 权限并集与 `homePath` 契约单元测试（API 设计 §3.1、§4.1、§6.2、§6.3）。

这些用例不依赖数据库：它们固定权限清单、并集口径、落地页计算，并验证
`app.services.permissions` 只是 P0-01A 权限表的包装入口，仓库里不存在第二套会漂移的权限表。
"""

from collections.abc import Sequence
from itertools import combinations
from uuid import uuid4

import pytest

import app.services.auth as auth_source
import app.services.permissions as permissions_module
from app.models.role import Role
from app.models.user import User
from app.services.auth import build_user_data
from app.services.permissions import home_path_for_permissions, permissions_for_roles

# API §3.1 权限代码清单；顺序即接口输出顺序。
PERMISSION_UNIVERSE: tuple[str, ...] = (
    "profile:self",
    "course:learn",
    "review:create",
    "quiz:take",
    "course:create",
    "course:manage:own",
    "course:manage:all",
    "course:audit",
    "course:reply:own",
    "category:manage",
    "review:moderate",
    "stats:own-courses",
    "stats:all",
    "quiz:manage:own",
    "user:manage",
)

# API §3.1 表格逐列核对结果：管理员 / 讲师 / 员工。
EXPECTED_ROLE_PERMISSIONS: dict[str, tuple[str, ...]] = {
    "admin": (
        "profile:self",
        "course:create",
        "course:manage:all",
        "course:audit",
        "category:manage",
        "review:moderate",
        "stats:own-courses",
        "stats:all",
        "quiz:manage:own",
        "user:manage",
    ),
    "lecturer": (
        "profile:self",
        "course:learn",
        "review:create",
        "quiz:take",
        "course:create",
        "course:manage:own",
        "course:reply:own",
        "stats:own-courses",
        "quiz:manage:own",
    ),
    "employee": (
        "profile:self",
        "course:learn",
        "review:create",
        "quiz:take",
    ),
}

# 初始化演示账号的角色分配（preparation/database/init/02_default_accounts.example.sql）。
DEMO_ACCOUNT_ROLES: dict[str, tuple[str, ...]] = {
    "admin": ("admin",),
    "lecturer": ("lecturer",),
    "lecturer2": ("lecturer",),
    "employee": ("employee",),
    "multi_role": ("lecturer", "employee"),
}

LEARNER_PERMISSIONS = ("course:learn", "review:create", "quiz:take")

ROLE_NAMES = {"admin": "管理员", "lecturer": "讲师", "employee": "员工", "guest": "访客"}


def make_user(*role_codes: str, username: str = "demo-user") -> User:
    roles = [
        Role(id=str(uuid4()), code=code, name=ROLE_NAMES.get(code, code)) for code in role_codes
    ]
    return User(
        id=str(uuid4()),
        username=username,
        password_hash="unused-in-this-test",
        display_name=f"示例 {username}",
        status="ENABLED",
        must_change_password=False,
        version=0,
        roles=roles,
    )


@pytest.mark.parametrize("role_code", sorted(EXPECTED_ROLE_PERMISSIONS))
def test_single_role_permissions_match_api_permission_table(role_code: str) -> None:
    assert permissions_for_roles([role_code]) == list(EXPECTED_ROLE_PERMISSIONS[role_code])


def test_admin_role_alone_grants_no_learner_capability() -> None:
    admin_permissions = permissions_for_roles(["admin"])

    assert not set(LEARNER_PERMISSIONS).intersection(admin_permissions)
    assert "course:manage:own" not in admin_permissions
    assert "course:reply:own" not in admin_permissions
    assert home_path_for_permissions(admin_permissions) == "/admin/dashboard"


def test_admin_with_employee_unions_learner_capability_without_losing_admin_scope() -> None:
    combined = permissions_for_roles(["admin", "employee"])
    expected = sorted(
        set(EXPECTED_ROLE_PERMISSIONS["admin"]) | set(EXPECTED_ROLE_PERMISSIONS["employee"]),
        key=PERMISSION_UNIVERSE.index,
    )

    assert combined == expected
    assert "course:learn" in combined
    assert "course:audit" in combined
    assert len(combined) == len(set(combined))
    assert home_path_for_permissions(combined) == "/admin/dashboard"


@pytest.mark.parametrize("role_order", [("admin", "lecturer"), ("lecturer", "admin")])
def test_permission_union_is_independent_of_role_order(role_order: Sequence[str]) -> None:
    expected = set(EXPECTED_ROLE_PERMISSIONS["admin"]) | set(EXPECTED_ROLE_PERMISSIONS["lecturer"])

    combined = permissions_for_roles(list(role_order))

    assert set(combined) == expected
    assert combined == sorted(expected, key=PERMISSION_UNIVERSE.index)


def test_lecturer2_is_treated_as_learner_on_other_lecturers_courses() -> None:
    # `lecturer2` 只有一个 lecturer 角色，因此他人已发布课程按普通学员口径访问。
    lecturer_permissions = permissions_for_roles(DEMO_ACCOUNT_ROLES["lecturer2"])

    assert set(LEARNER_PERMISSIONS).issubset(lecturer_permissions)
    assert "course:manage:own" in lecturer_permissions
    assert "course:manage:all" not in lecturer_permissions
    assert "course:audit" not in lecturer_permissions
    assert "user:manage" not in lecturer_permissions


def test_employee_only_holds_learner_slice() -> None:
    employee_permissions = permissions_for_roles(["employee"])

    assert set(employee_permissions) == set(EXPECTED_ROLE_PERMISSIONS["employee"])
    assert "course:create" not in employee_permissions
    assert "stats:own-courses" not in employee_permissions


def test_multi_role_account_permission_union_is_lecturer_plus_employee() -> None:
    combined = permissions_for_roles(DEMO_ACCOUNT_ROLES["multi_role"])

    assert set(combined) == set(EXPECTED_ROLE_PERMISSIONS["lecturer"])
    assert "course:learn" in combined
    assert "course:manage:all" not in combined
    assert home_path_for_permissions(combined) == "/lecturer/dashboard"


def test_unknown_role_and_empty_roles_grant_nothing() -> None:
    assert permissions_for_roles([]) == []
    assert permissions_for_roles(["guest"]) == []
    assert home_path_for_permissions(permissions_for_roles(["guest"])) == "/403"


def test_permission_codes_are_always_within_the_declared_whitelist() -> None:
    role_codes = sorted(EXPECTED_ROLE_PERMISSIONS)
    for size in range(len(role_codes) + 1):
        for combination in combinations(role_codes, size):
            granted = permissions_for_roles(list(combination))

            assert set(granted) <= set(PERMISSION_UNIVERSE)
            assert granted == sorted(set(granted), key=PERMISSION_UNIVERSE.index)


@pytest.mark.parametrize(
    ("role_codes", "expected_home"),
    [
        (("admin",), "/admin/dashboard"),
        (("admin", "employee"), "/admin/dashboard"),
        (("admin", "lecturer"), "/admin/dashboard"),
        (("lecturer",), "/lecturer/dashboard"),
        (("lecturer", "employee"), "/lecturer/dashboard"),
        (("employee",), "/employee/dashboard"),
        (("guest",), "/403"),
        ((), "/403"),
    ],
)
def test_home_path_is_computed_from_permission_union(
    role_codes: Sequence[str],
    expected_home: str,
) -> None:
    assert home_path_for_permissions(permissions_for_roles(list(role_codes))) == expected_home


def test_home_path_prefers_highest_granted_scope() -> None:
    assert home_path_for_permissions(["course:audit", "course:manage:own", "course:learn"]) == (
        "/admin/dashboard"
    )
    assert home_path_for_permissions(["course:manage:own", "course:learn"]) == "/lecturer/dashboard"
    assert home_path_for_permissions(["course:learn"]) == "/employee/dashboard"
    assert home_path_for_permissions(["profile:self"]) == "/403"


def test_user_model_and_home_path_share_the_permission_source() -> None:
    for username, role_codes in DEMO_ACCOUNT_ROLES.items():
        user = make_user(*role_codes, username=username)
        user_data = build_user_data(user)

        assert user_data.permissions == permissions_for_roles(list(role_codes))
        assert [role.code for role in user_data.roles] == sorted(role_codes)
        assert home_path_for_permissions(user_data.permissions) == home_path_for_permissions(
            permissions_for_roles(list(role_codes))
        )


def test_permissions_service_delegates_to_the_single_permission_table(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert not hasattr(permissions_module, "_ROLE_PERMISSIONS")
    assert not hasattr(permissions_module, "_PERMISSION_ORDER")

    monkeypatch.setitem(
        auth_source._ROLE_PERMISSIONS,
        "employee",
        frozenset({"profile:self", "course:audit"}),
    )

    assert permissions_for_roles(["employee"]) == ["profile:self", "course:audit"]
    assert home_path_for_permissions(permissions_for_roles(["employee"])) == "/admin/dashboard"
