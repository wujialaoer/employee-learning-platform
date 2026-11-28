"""P1-05 用户管理真实 MariaDB 契约测试（API 设计 §15）。

只允许连接 ``DATABASE_URL`` 指定的独立空库 ``elp_w3b_test``；canonical SQL 提供表、触发器、
引用角色和幂等唯一键。覆盖全部 ``user:manage`` 路由、分页、版本、会话撤销、最后管理员并发
保护、密码重置幂等与操作日志脱敏。
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import Any
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import Engine, create_engine, make_url, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.db.session import get_db
from app.db.sql_baseline import execute_baseline
from app.main import create_app
from app.models.role import Role
from app.models.session import AuthSession
from app.models.user import User
from app.services import user_management as user_management_service
from app.services.password import verify_password
from tests.test_courses_support import (
    ROLE_SEEDS,
    TEST_PASSWORD,
    TEST_PASSWORD_HASH,
    TEST_SIGNING_SECRET,
    ActorFactory,
    actor_factory,
    assert_error,
    assert_ok,
    reload,
    table_count,
    truncate_test_database,
)

TEST_DATABASE_NAME = "elp_w3b_test"
CREATED_PASSWORD = "CreatedPass123"
RESET_PASSWORD = "ResetPass456"
OTHER_RESET_PASSWORD = "OtherReset789"
BASE_USERS = ("admin", "employee", "lecturer", "disabled", "multi")


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    value = os.environ.get("DATABASE_URL")
    if not value:
        raise RuntimeError("DATABASE_URL must point to the isolated elp_w3b_test database")
    parsed = make_url(value)
    if (
        parsed.drivername != "mariadb+pymysql"
        or parsed.database != TEST_DATABASE_NAME
        or parsed.host not in {"127.0.0.1", "localhost"}
    ):
        raise RuntimeError("P1-05 tests must target isolated MariaDB elp_w3b_test")
    instance = create_engine(value, pool_pre_ping=True)
    with instance.begin() as connection:
        installed = connection.exec_driver_sql("SHOW TABLES LIKE 'users'").first()
        if installed is None:
            execute_baseline(connection)
    try:
        yield instance
    finally:
        instance.dispose()


@pytest.fixture
def database(engine: Engine) -> Iterator[sessionmaker[Session]]:
    truncate_test_database(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as session:
        for code, (role_id, name) in ROLE_SEEDS.items():
            session.add(Role(id=role_id, code=code, name=name))
        session.flush()
        roles = {role.code: role for role in session.scalars(select(Role))}
        assignments: dict[str, tuple[str, ...]] = {
            "admin": ("admin",),
            "employee": ("employee",),
            "lecturer": ("lecturer",),
            "disabled": ("employee",),
            "multi": ("lecturer", "employee"),
        }
        for username in BASE_USERS:
            session.add(
                User(
                    id=str(uuid4()),
                    username=username,
                    password_hash=TEST_PASSWORD_HASH,
                    display_name=f"示例 {username}",
                    status="DISABLED" if username == "disabled" else "ENABLED",
                    must_change_password=username == "disabled",
                    version=0,
                    roles=[roles[code] for code in assignments[username]],
                )
            )
        session.commit()
    try:
        yield factory
    finally:
        pass


@pytest.fixture
def db(database: sessionmaker[Session]) -> Iterator[Session]:
    with database() as session:
        yield session


@pytest.fixture
def application(database: sessionmaker[Session]) -> FastAPI:
    settings = Settings(
        app_env="test",
        database_url=os.environ["DATABASE_URL"],
        minio_access_key="test-access",
        minio_secret_key=TEST_SIGNING_SECRET,
        session_cookie_secure=True,
        session_cookie_samesite="lax",
        session_ttl_seconds=3600,
        trusted_hosts=["testserver", "localhost", "127.0.0.1"],
        cors_allowed_origins=["http://localhost:5173"],
    )
    app = create_app(settings)

    def override_get_db() -> Iterator[Session]:
        with database() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    return app


@pytest.fixture
def actors(application: FastAPI) -> Iterator[ActorFactory]:
    with actor_factory(application) as factory:
        yield factory


def seed_user(
    db: Session,
    *,
    username: str,
    role_codes: Sequence[str] = ("employee",),
    status: str = "ENABLED",
    must_change_password: bool = False,
    display_name: str | None = None,
    version: int = 0,
) -> User:
    roles = {role.code: role for role in db.scalars(select(Role))}
    user = User(
        id=str(uuid4()),
        username=username,
        password_hash=TEST_PASSWORD_HASH,
        display_name=display_name or f"用户 {username}",
        status=status,
        must_change_password=must_change_password,
        version=version,
        roles=[roles[code] for code in role_codes],
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def user_id(db: Session, username: str) -> str:
    reload(db)
    value = db.scalar(select(User.id).where(User.username == username))
    assert value is not None
    return str(value)


def stored_user(db: Session, username: str) -> User:
    reload(db)
    value = db.scalar(select(User).where(User.username == username))
    assert value is not None
    return value


def session_rows(db: Session, target_user_id: str) -> list[AuthSession]:
    reload(db)
    return list(db.scalars(select(AuthSession).where(AuthSession.user_id == target_user_id)))


def operation_rows(db: Session, target_user_id: str) -> list[dict[str, Any]]:
    reload(db)
    rows = db.execute(
        text(
            "SELECT action, detail_json FROM operation_logs"
            " WHERE target_type = 'user' AND target_id = :user_id"
            " ORDER BY created_at DESC, id DESC"
        ),
        {"user_id": target_user_id},
    ).mappings()
    result: list[dict[str, Any]] = []
    for row in rows:
        detail = row["detail_json"]
        result.append(
            {
                "action": str(row["action"]),
                "detail": json.loads(detail) if isinstance(detail, str) else detail,
            }
        )
    return result


def assert_sessions_revoked(db: Session, target_user_id: str) -> None:
    rows = session_rows(db, target_user_id)
    assert rows
    assert all(row.revoked_at is not None for row in rows)


def create_user_request(username: str = "new_employee") -> dict[str, Any]:
    return {
        "username": username,
        "displayName": "新员工",
        "roleCodes": ["employee"],
        "temporaryPassword": CREATED_PASSWORD,
    }


def test_management_routes_require_authentication(client: TestClient) -> None:
    assert_error(client.get("/api/v1/roles"), 401, "UNAUTHENTICATED")
    assert_error(client.get("/api/v1/admin/users"), 401, "UNAUTHENTICATED")


def test_every_management_route_requires_user_manage(actors: ActorFactory, db: Session) -> None:
    employee = actors.login("employee")
    target_id = employee.user_id
    calls: list[tuple[Response, int]] = [
        (employee.client.get("/api/v1/roles"), 200),
        (employee.client.get("/api/v1/admin/users"), 200),
        (employee.client.get(f"/api/v1/admin/users/{target_id}"), 200),
        (
            employee.client.post(
                "/api/v1/admin/users",
                json=create_user_request("forbidden_create"),
                headers=employee.headers(),
            ),
            201,
        ),
        (
            employee.client.patch(
                f"/api/v1/admin/users/{target_id}",
                json={"displayName": "越权改名", "version": 0},
                headers=employee.headers(),
            ),
            200,
        ),
        (
            employee.client.put(
                f"/api/v1/admin/users/{target_id}/roles",
                json={"roleCodes": ["lecturer"], "version": 0},
                headers=employee.headers(),
            ),
            200,
        ),
        (
            employee.client.patch(
                f"/api/v1/admin/users/{target_id}/status",
                json={"status": "DISABLED", "reason": "越权", "version": 0},
                headers=employee.headers(),
            ),
            200,
        ),
        (
            employee.client.post(
                f"/api/v1/admin/users/{target_id}/password-reset",
                json={"temporaryPassword": RESET_PASSWORD},
                headers=employee.headers({"Idempotency-Key": "forbidden"}),
            ),
            200,
        ),
        (
            employee.client.get(f"/api/v1/admin/users/{target_id}/operation-logs"),
            200,
        ),
    ]
    for response, success_status in calls:
        assert_error(response, 403, "FORBIDDEN")
        assert response.status_code != success_status
    assert table_count(db, "users") == len(BASE_USERS)
    assert table_count(db, "operation_logs") == 0
    assert stored_user(db, "employee").status == "ENABLED"


def test_roles_are_fixed_and_permission_union_includes_user_manage(
    actors: ActorFactory, db: Session
) -> None:
    admin = actors.login("admin")
    roles = assert_ok(admin.client.get("/api/v1/roles"))
    assert roles == {
        "items": [
            {"code": "admin", "name": "管理员"},
            {"code": "lecturer", "name": "讲师"},
            {"code": "employee", "name": "员工"},
        ]
    }

    seed_user(db, username="boss", role_codes=("admin", "employee"))
    boss = actors.login("boss")
    me = assert_ok(boss.client.get("/api/v1/users/me"))
    assert "user:manage" in me["permissions"]
    assert "course:learn" in me["permissions"]
    assert_ok(boss.client.get("/api/v1/roles"))


def test_user_list_filters_and_pagination(actors: ActorFactory, db: Session) -> None:
    admin = actors.login("admin")
    for index in range(4):
        seed_user(
            db,
            username=f"alpha_{index}",
            display_name=f"Alpha 员工 {index}",
            role_codes=("lecturer",) if index % 2 else ("employee",),
            status="DISABLED" if index == 3 else "ENABLED",
        )

    first = assert_ok(admin.client.get("/api/v1/admin/users?page=1&pageSize=2"))
    second = assert_ok(admin.client.get("/api/v1/admin/users?page=2&pageSize=2"))
    assert first["total"] == len(BASE_USERS) + 4
    assert first["page"] == 1 and first["pageSize"] == 2
    assert first["totalPages"] == (first["total"] + 1) // 2
    assert len(first["items"]) == len(second["items"]) == 2
    assert {item["id"] for item in first["items"]}.isdisjoint(
        item["id"] for item in second["items"]
    )

    keyword = assert_ok(admin.client.get("/api/v1/admin/users?keyword=ALPHA"))
    assert keyword["total"] == 4
    lecturer = assert_ok(admin.client.get("/api/v1/admin/users?roleCode=lecturer"))
    assert lecturer["total"] == 4
    disabled = assert_ok(admin.client.get("/api/v1/admin/users?status=DISABLED"))
    assert disabled["total"] == 2
    assert all(item["status"] == "DISABLED" for item in disabled["items"])

    for query in ("roleCode=guest", "status=UNKNOWN", "page=0", "pageSize=101"):
        assert_error(admin.client.get(f"/api/v1/admin/users?{query}"), 400, "VALIDATION_ERROR")


def test_create_user_uses_argon2id_force_change_and_safe_log(
    actors: ActorFactory, db: Session
) -> None:
    admin = actors.login("admin")
    response = admin.client.post(
        "/api/v1/admin/users",
        json=create_user_request(),
        headers=admin.headers(),
    )
    created = assert_ok(response, status_code=201)
    assert created["username"] == "new_employee"
    assert created["displayName"] == "新员工"
    assert created["status"] == "ENABLED"
    assert created["mustChangePassword"] is True
    assert created["version"] == 0
    assert created["lastLoginAt"] is None
    assert created["roles"] == [{"code": "employee", "name": "员工"}]
    assert "user:manage" not in created["permissions"]
    assert CREATED_PASSWORD not in response.text
    assert "passwordHash" not in response.text and "temporaryPassword" not in response.text

    stored = stored_user(db, "new_employee")
    assert stored.password_hash.startswith("$argon2id$")
    assert stored.password_hash != CREATED_PASSWORD
    assert verify_password(CREATED_PASSWORD, stored.password_hash)
    logs = operation_rows(db, stored.id)
    assert [row["action"] for row in logs] == ["USER_CREATE"]
    assert CREATED_PASSWORD not in json.dumps(logs)
    assert stored.password_hash not in json.dumps(logs)


def test_create_rejects_case_insensitive_duplicate_and_invalid_input(
    actors: ActorFactory, db: Session
) -> None:
    admin = actors.login("admin")
    duplicate = admin.client.post(
        "/api/v1/admin/users",
        json=create_user_request("EmPlOyEe"),
        headers=admin.headers(),
    )
    payload = assert_error(duplicate, 400, "VALIDATION_ERROR")
    assert payload["errors"][0]["field"] == "username"
    assert table_count(db, "users") == len(BASE_USERS)

    invalid_bodies = [
        {**create_user_request("empty_roles"), "roleCodes": []},
        {**create_user_request("unknown_role"), "roleCodes": ["guest"]},
        {**create_user_request("duplicate_roles"), "roleCodes": ["employee", "employee"]},
        {**create_user_request("weak_password"), "temporaryPassword": "onlyletters"},
        {**create_user_request("short_name"), "displayName": "   "},
    ]
    for body in invalid_bodies:
        response = admin.client.post("/api/v1/admin/users", json=body, headers=admin.headers())
        assert_error(response, 400, "VALIDATION_ERROR")
    assert table_count(db, "users") == len(BASE_USERS)
    assert table_count(db, "operation_logs") == 0


def test_user_detail_contains_profile_and_recent_operations(
    actors: ActorFactory, db: Session
) -> None:
    admin = actors.login("admin")
    created = assert_ok(
        admin.client.post(
            "/api/v1/admin/users",
            json=create_user_request("detail_user"),
            headers=admin.headers(),
        ),
        status_code=201,
    )
    detail = assert_ok(admin.client.get(f"/api/v1/admin/users/{created['id']}"))
    assert detail["id"] == created["id"]
    assert detail["username"] == "detail_user"
    assert detail["lastLoginAt"] is None
    assert detail["recentOperations"][0]["action"] == "USER_CREATE"
    assert detail["recentOperations"][0]["operator"]["id"] == admin.user_id
    assert detail["recentOperations"][0]["targetUser"]["id"] == created["id"]
    assert_error(admin.client.get(f"/api/v1/admin/users/{uuid4()}"), 404, "NOT_FOUND")
    assert table_count(db, "operation_logs") == 1


def test_profile_update_checks_version_and_does_not_revoke_target_session(
    actors: ActorFactory, db: Session
) -> None:
    admin = actors.login("admin")
    employee = actors.login("employee")
    path = f"/api/v1/admin/users/{employee.user_id}"
    stale = admin.client.patch(
        path,
        json={"displayName": "过期名称", "version": 9},
        headers=admin.headers(),
    )
    payload = assert_error(stale, 409, "VERSION_CONFLICT")
    assert payload["data"] == {"version": 0}
    assert table_count(db, "operation_logs") == 0

    updated = assert_ok(
        admin.client.patch(
            path,
            json={"displayName": "  新显示名称  ", "version": 0},
            headers=admin.headers(),
        )
    )
    assert updated["displayName"] == "新显示名称"
    assert updated["username"] == "employee"
    assert updated["version"] == 1
    assert assert_ok(employee.client.get("/api/v1/users/me"))["displayName"] == "新显示名称"
    assert all(row.revoked_at is None for row in session_rows(db, employee.user_id))
    assert operation_rows(db, employee.user_id)[0]["action"] == "USER_PROFILE_UPDATE"

    forbidden = admin.client.patch(
        path,
        json={"displayName": "不能改用户名", "username": "hacked", "version": 1},
        headers=admin.headers(),
    )
    assert_error(forbidden, 400, "VALIDATION_ERROR")
    assert stored_user(db, "employee").username == "employee"


def test_role_assignment_revokes_all_target_sessions_and_checks_version(
    actors: ActorFactory, db: Session
) -> None:
    admin = actors.login("admin")
    employee_a = actors.login("employee")
    employee_b = actors.login("employee")
    path = f"/api/v1/admin/users/{employee_a.user_id}/roles"
    invalid = admin.client.put(
        path,
        json={"roleCodes": ["employee", "employee"], "version": 0},
        headers=admin.headers(),
    )
    assert_error(invalid, 400, "VALIDATION_ERROR")

    updated = assert_ok(
        admin.client.put(
            path,
            json={"roleCodes": ["employee", "lecturer"], "version": 0},
            headers=admin.headers(),
        )
    )
    assert [role["code"] for role in updated["roles"]] == ["employee", "lecturer"]
    assert "course:create" in updated["permissions"]
    assert "course:learn" in updated["permissions"]
    assert updated["version"] == 1
    assert_sessions_revoked(db, employee_a.user_id)
    assert_error(employee_a.client.get("/api/v1/users/me"), 401, "UNAUTHENTICATED")
    assert_error(employee_b.client.get("/api/v1/users/me"), 401, "UNAUTHENTICATED")
    assert_ok(admin.client.get("/api/v1/roles"))

    stale = admin.client.put(
        path,
        json={"roleCodes": ["employee"], "version": 0},
        headers=admin.headers(),
    )
    assert assert_error(stale, 409, "VERSION_CONFLICT")["data"] == {"version": 1}
    assert operation_rows(db, employee_a.user_id)[0]["action"] == "USER_ROLE_UPDATE"


def test_disable_and_enable_revoke_sessions_without_clearing_force_change(
    actors: ActorFactory, db: Session
) -> None:
    admin = actors.login("admin")
    employee_a = actors.login("employee")
    employee_b = actors.login("employee")
    target = stored_user(db, "employee")
    target.must_change_password = True
    db.commit()
    path = f"/api/v1/admin/users/{employee_a.user_id}/status"

    disabled = assert_ok(
        admin.client.patch(
            path,
            json={"status": "DISABLED", "reason": "员工离职", "version": 0},
            headers=admin.headers(),
        )
    )
    assert disabled["status"] == "DISABLED"
    assert disabled["mustChangePassword"] is True
    assert disabled["version"] == 1
    assert_sessions_revoked(db, employee_a.user_id)
    assert_error(employee_a.client.get("/api/v1/users/me"), 401, "UNAUTHENTICATED")
    assert_error(employee_b.client.get("/api/v1/users/me"), 401, "UNAUTHENTICATED")

    enabled = assert_ok(
        admin.client.patch(
            path,
            json={"status": "ENABLED", "version": 1},
            headers=admin.headers(),
        )
    )
    assert enabled["status"] == "ENABLED"
    assert enabled["mustChangePassword"] is True
    assert enabled["version"] == 2
    actions = [row["action"] for row in operation_rows(db, employee_a.user_id)]
    assert actions == ["USER_ENABLE", "USER_DISABLE"]
    assert operation_rows(db, employee_a.user_id)[1]["detail"]["after"]["reason"] == "员工离职"


def test_admin_cannot_disable_self(actors: ActorFactory, db: Session) -> None:
    admin = actors.login("admin")
    me = assert_ok(admin.client.get("/api/v1/users/me"))
    response = admin.client.patch(
        f"/api/v1/admin/users/{admin.user_id}/status",
        json={"status": "DISABLED", "reason": "自停用", "version": me["version"]},
        headers=admin.headers(),
    )
    assert_error(response, 409, "INVALID_STATE_TRANSITION")
    assert stored_user(db, "admin").status == "ENABLED"
    assert_ok(admin.client.get("/api/v1/roles"))
    assert table_count(db, "operation_logs") == 0


def test_last_enabled_admin_role_cannot_be_removed(actors: ActorFactory, db: Session) -> None:
    admin = actors.login("admin")
    response = admin.client.put(
        f"/api/v1/admin/users/{admin.user_id}/roles",
        json={"roleCodes": ["employee"], "version": 0},
        headers=admin.headers(),
    )
    assert_error(response, 409, "INVALID_STATE_TRANSITION")
    stored = stored_user(db, "admin")
    assert stored.status == "ENABLED" and stored.version == 0
    assert [role.code for role in stored.roles] == ["admin"]
    assert_ok(admin.client.get("/api/v1/roles"))
    assert table_count(db, "operation_logs") == 0


@pytest.mark.parametrize("operation", ["roles", "status"])
def test_concurrent_admin_removal_preserves_last_admin(
    operation: str,
    actors: ActorFactory,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seed_user(db, username="admin_two", role_codes=("admin",))
    admin_a = actors.login("admin")
    admin_b = actors.login("admin_two")
    barrier = Barrier(2)
    original_lock = user_management_service._lock_enabled_admins

    def synchronized_lock(session: Session) -> list[User]:
        barrier.wait(timeout=10)
        return original_lock(session)

    monkeypatch.setattr(user_management_service, "_lock_enabled_admins", synchronized_lock)

    def disable_admin(actor: Any, target_id: str) -> Response:
        if operation == "roles":
            return actor.client.put(
                f"/api/v1/admin/users/{target_id}/roles",
                json={"roleCodes": ["employee"], "version": 0},
                headers=actor.headers(),
            )
        return actor.client.patch(
            f"/api/v1/admin/users/{target_id}/status",
            json={"status": "DISABLED", "reason": "并发保护", "version": 0},
            headers=actor.headers(),
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(disable_admin, admin_a, admin_b.user_id)
        second = pool.submit(disable_admin, admin_b, admin_a.user_id)
        responses = [first.result(timeout=20), second.result(timeout=20)]

    assert sorted(response.status_code for response in responses) == [200, 409]
    for response in responses:
        if response.status_code == 409:
            assert response.json()["code"] in {
                "INVALID_STATE_TRANSITION",
                "VERSION_CONFLICT",
            }
    reload(db)
    remaining = list(
        db.scalars(
            select(User).where(
                User.status == "ENABLED",
                User.roles.any(Role.code == "admin"),
            )
        )
    )
    assert len(remaining) == 1


def test_password_reset_is_idempotent_revokes_sessions_and_redacts_secrets(
    actors: ActorFactory,
    db: Session,
    caplog: pytest.LogCaptureFixture,
) -> None:
    admin = actors.login("admin")
    employee_a = actors.login("employee")
    employee_b = actors.login("employee")
    old_hash = stored_user(db, "employee").password_hash
    session_token = employee_a.client.cookies.get("elp_session")
    csrf_token = employee_a.csrf
    path = f"/api/v1/admin/users/{employee_a.user_id}/password-reset"
    body = {"temporaryPassword": RESET_PASSWORD}

    missing = admin.client.post(path, json=body, headers=admin.headers())
    assert_error(missing, 400, "INVALID_REQUEST")
    assert stored_user(db, "employee").password_hash == old_hash

    first_response = admin.client.post(
        path, json=body, headers=admin.headers({"Idempotency-Key": "reset-once"})
    )
    first = assert_ok(first_response)
    replay_response = admin.client.post(
        path, json=body, headers=admin.headers({"Idempotency-Key": "reset-once"})
    )
    replay = assert_ok(replay_response)
    assert first == replay == {"reset": True}
    conflict = admin.client.post(
        path,
        json={"temporaryPassword": OTHER_RESET_PASSWORD},
        headers=admin.headers({"Idempotency-Key": "reset-once"}),
    )
    assert_error(conflict, 409, "IDEMPOTENCY_CONFLICT")

    stored = stored_user(db, "employee")
    assert stored.password_hash.startswith("$argon2id$")
    assert stored.password_hash != old_hash
    assert verify_password(RESET_PASSWORD, stored.password_hash)
    assert not verify_password(TEST_PASSWORD, stored.password_hash)
    assert stored.must_change_password is True and stored.version == 1
    assert_sessions_revoked(db, employee_a.user_id)
    assert_error(employee_a.client.get("/api/v1/users/me"), 401, "UNAUTHENTICATED")
    assert_error(employee_b.client.get("/api/v1/users/me"), 401, "UNAUTHENTICATED")
    assert_ok(admin.client.get("/api/v1/roles"))

    assert table_count(db, "idempotency_keys") == 1
    logs = operation_rows(db, employee_a.user_id)
    assert [row["action"] for row in logs] == ["USER_PASSWORD_RESET"]
    serialized_logs = json.dumps(logs)
    for secret in (
        RESET_PASSWORD,
        OTHER_RESET_PASSWORD,
        old_hash,
        stored.password_hash,
        session_token,
        csrf_token,
    ):
        assert secret not in serialized_logs
        assert secret not in first_response.text
        assert secret not in replay_response.text
        assert secret not in caplog.text


def test_operation_logs_cover_all_writes_and_pagination(actors: ActorFactory, db: Session) -> None:
    admin = actors.login("admin")
    created = assert_ok(
        admin.client.post(
            "/api/v1/admin/users",
            json=create_user_request("logged_user"),
            headers=admin.headers(),
        ),
        status_code=201,
    )
    target_id = created["id"]
    assert_ok(
        admin.client.patch(
            f"/api/v1/admin/users/{target_id}",
            json={"displayName": "日志用户", "version": 0},
            headers=admin.headers(),
        )
    )
    assert_ok(
        admin.client.put(
            f"/api/v1/admin/users/{target_id}/roles",
            json={"roleCodes": ["employee", "lecturer"], "version": 1},
            headers=admin.headers(),
        )
    )
    assert_ok(
        admin.client.patch(
            f"/api/v1/admin/users/{target_id}/status",
            json={"status": "DISABLED", "reason": "离职", "version": 2},
            headers=admin.headers(),
        )
    )
    assert_ok(
        admin.client.patch(
            f"/api/v1/admin/users/{target_id}/status",
            json={"status": "ENABLED", "version": 3},
            headers=admin.headers(),
        )
    )
    assert_ok(
        admin.client.post(
            f"/api/v1/admin/users/{target_id}/password-reset",
            json={"temporaryPassword": RESET_PASSWORD},
            headers=admin.headers({"Idempotency-Key": "logged-reset"}),
        )
    )

    response = admin.client.get(
        f"/api/v1/admin/users/{target_id}/operation-logs?page=1&pageSize=100"
    )
    data = assert_ok(response)
    assert data["total"] == 6 and data["totalPages"] == 1
    assert [item["action"] for item in data["items"]] == [
        "USER_PASSWORD_RESET",
        "USER_ENABLE",
        "USER_DISABLE",
        "USER_ROLE_UPDATE",
        "USER_PROFILE_UPDATE",
        "USER_CREATE",
    ]
    assert all(item["operator"]["id"] == admin.user_id for item in data["items"])
    assert all(item["targetUser"]["id"] == target_id for item in data["items"])
    assert all(set(item["detail"]) == {"before", "after"} for item in data["items"])
    assert all(item["createdAt"].endswith("Z") for item in data["items"])
    assert RESET_PASSWORD not in response.text
    assert "passwordHash" not in response.text and "temporaryPassword" not in response.text

    page_one = assert_ok(
        admin.client.get(f"/api/v1/admin/users/{target_id}/operation-logs?page=1&pageSize=2")
    )
    page_two = assert_ok(
        admin.client.get(f"/api/v1/admin/users/{target_id}/operation-logs?page=2&pageSize=2")
    )
    assert page_one["totalPages"] == page_two["totalPages"] == 3
    assert {item["id"] for item in page_one["items"]}.isdisjoint(
        item["id"] for item in page_two["items"]
    )


def test_write_requires_csrf_and_no_delete_route_exists(actors: ActorFactory, db: Session) -> None:
    admin = actors.login("admin")
    response = admin.client.post("/api/v1/admin/users", json=create_user_request("no_csrf"))
    assert_error(response, 403, "CSRF_TOKEN_MISSING")
    assert table_count(db, "users") == len(BASE_USERS)

    target_id = user_id(db, "employee")
    deleted = admin.client.delete(f"/api/v1/admin/users/{target_id}", headers=admin.headers())
    assert deleted.status_code == 405
    assert stored_user(db, "employee").status == "ENABLED"
