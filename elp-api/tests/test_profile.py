"""P0-03A 个人中心接口契约测试（API 设计 §5.1、§6.1、§6.3、§16）。

应用与数据库都在本模块内局部创建：FastAPI 由 `create_app` 生成后只注册 P0-01A 的 auth 路由、
P0-03A 的 users 路由和统一 AuthError 异常处理器，持久化使用内存 SQLite，不依赖本机 MariaDB，
也不修改共享 conftest。`/protected` 与 `/business` 是只为验证强制改密白名单而存在的测试路由。
"""

from collections.abc import Iterator, Sequence
from datetime import timedelta
from typing import Annotated, Any
from uuid import uuid4

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1 import auth, users
from app.core import security
from app.core.config import Settings
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models.role import Role
from app.models.session import AuthSession
from app.models.user import User
from app.schemas.users import DISPLAY_NAME_MAX_LENGTH
from app.services.auth import login_rate_limiter
from app.services.password import hash_password
from app.services.session import (
    PRE_CSRF_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    AuthError,
    CurrentSession,
    get_current_session,
)

TEST_PASSWORD = "InitialPass123"
NEW_PASSWORD = "ChangedPass456"
TEST_PASSWORD_HASH = hash_password(TEST_PASSWORD)

# API §5.1 用户模型字段。
PROFILE_MODEL_FIELDS = {
    "id",
    "username",
    "displayName",
    "status",
    "roles",
    "permissions",
    "mustChangePassword",
    "version",
    "createdAt",
}
# API §6.3 `GET /users/me` 在用户模型外额外返回的三个恢复字段。
ME_EXTRA_FIELDS = {"csrfToken", "sessionExpiresAt", "homePath"}
ME_FIELDS = PROFILE_MODEL_FIELDS | ME_EXTRA_FIELDS
# API §6.2 登录响应的 `user` 使用同一模型但不含 `createdAt`。
LOGIN_USER_FIELDS = PROFILE_MODEL_FIELDS - {"createdAt"}

EMPLOYEE_PERMISSIONS = ["profile:self", "course:learn", "review:create", "quiz:take"]

ROLE_SEEDS = {
    "admin": ("00000000-0000-4000-8000-000000000001", "管理员"),
    "lecturer": ("00000000-0000-4000-8000-000000000002", "讲师"),
    "employee": ("00000000-0000-4000-8000-000000000003", "员工"),
}

CurrentSessionDependency = Annotated[CurrentSession, Depends(get_current_session)]


@pytest.fixture
def database() -> Iterator[sessionmaker[Session]]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    try:
        yield factory
    finally:
        engine.dispose()


@pytest.fixture
def db(database: sessionmaker[Session]) -> Iterator[Session]:
    with database() as session:
        yield session


@pytest.fixture
def roles(db: Session) -> dict[str, Role]:
    role_rows = {
        code: Role(id=role_id, code=code, name=name)
        for code, (role_id, name) in ROLE_SEEDS.items()
    }
    db.add_all(role_rows.values())
    db.commit()
    return role_rows


@pytest.fixture
def application(database: sessionmaker[Session]) -> FastAPI:
    settings = Settings(
        app_env="test",
        minio_secret_key="unit-test-only-auth-signing-secret",
        session_cookie_secure=True,
        session_cookie_samesite="lax",
        session_ttl_seconds=120,
    )
    application = create_app(settings)
    application.include_router(auth.router, prefix="/api/v1")
    application.include_router(users.router, prefix="/api/v1")
    application.add_exception_handler(AuthError, auth.handle_auth_error)

    def override_get_db() -> Iterator[Session]:
        with database() as session:
            yield session

    application.dependency_overrides[get_db] = override_get_db

    @application.get("/api/v1/protected")
    def protected(current: CurrentSessionDependency) -> dict[str, str]:
        return {"userId": current.user.id}

    @application.post("/api/v1/business")
    def business(current: CurrentSessionDependency) -> dict[str, str]:
        return {"userId": current.user.id}

    return application


@pytest.fixture
def client(application: FastAPI) -> Iterator[TestClient]:
    login_rate_limiter.clear()
    with TestClient(application, base_url="https://testserver") as test_client:
        yield test_client
    login_rate_limiter.clear()


def seed_user(
    db: Session,
    roles: dict[str, Role],
    *,
    username: str = "employee",
    role_codes: Sequence[str] = ("employee",),
    status: str = "ENABLED",
    must_change_password: bool = False,
    display_name: str = "示例员工",
    version: int = 0,
) -> User:
    user = User(
        id=str(uuid4()),
        username=username,
        password_hash=TEST_PASSWORD_HASH,
        display_name=display_name,
        status=status,
        must_change_password=must_change_password,
        version=version,
        roles=[roles[code] for code in role_codes],
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def get_pre_csrf(client: TestClient) -> str:
    response = client.get("/api/v1/auth/csrf")
    assert response.status_code == 200
    token: str = response.json()["data"]["csrfToken"]
    return token


def login(
    client: TestClient,
    *,
    username: str = "employee",
    password: str = TEST_PASSWORD,
) -> dict[str, Any]:
    """Run the P0-01A login handshake and return the login `data` payload."""
    csrf_token = get_pre_csrf(client)
    response = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert response.status_code == 200, response.text
    data: dict[str, Any] = response.json()["data"]
    return data


def authenticate(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
    **seed_kwargs: Any,
) -> tuple[User, dict[str, Any]]:
    """Seed a user, log in with the P0-01A flow and return the row plus login payload."""
    user = seed_user(db, roles, **seed_kwargs)
    return user, login(client, username=user.username)


def session_row(db: Session) -> AuthSession:
    row = db.scalar(select(AuthSession))
    assert row is not None
    return row


def read_me(client: TestClient) -> Response:
    return client.get("/api/v1/users/me")


def me_data(client: TestClient) -> dict[str, Any]:
    response = read_me(client)
    assert response.status_code == 200, response.text
    data: dict[str, Any] = response.json()["data"]
    return data


def patch_me(
    client: TestClient,
    csrf_token: str,
    *,
    display_name: str = "新的显示名称",
    version: int = 0,
) -> Response:
    return client.patch(
        "/api/v1/users/me",
        json={"displayName": display_name, "version": version},
        headers={"X-CSRF-Token": csrf_token},
    )


def assert_error_envelope(
    response: Response,
    status_code: int,
    code: str,
    *,
    no_store: bool = True,
) -> dict[str, Any]:
    assert response.status_code == status_code, response.text
    payload: dict[str, Any] = response.json()
    assert payload["code"] == code
    assert payload["requestId"] == response.headers["x-request-id"]
    # 共享的 RequestValidationError 处理器目前不写缓存头，no-store 只断言业务错误路径。
    if no_store:
        assert response.headers["cache-control"] == "no-store"
    return payload


def assert_validation_error(
    response: Response,
    expected_fields: Sequence[str] | None = None,
) -> dict[str, Any]:
    payload = assert_error_envelope(response, 400, "VALIDATION_ERROR", no_store=False)
    assert payload["data"] is None
    errors = payload["errors"] or []
    if expected_fields is not None:
        assert [error["field"] for error in errors] == list(expected_fields)
    assert errors
    return payload


def test_users_me_returns_contract_fields_with_no_store(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    user, login_data = authenticate(
        client,
        db,
        roles,
        username="employee",
        display_name="示例员工",
    )
    session_token = client.cookies.get(SESSION_COOKIE_NAME)
    assert session_token

    response = read_me(client)

    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    assert not response.headers.get_list("set-cookie")
    payload = response.json()
    assert payload["code"] == "OK"
    assert payload["requestId"] == response.headers["x-request-id"]
    data = payload["data"]
    assert set(data) == ME_FIELDS
    assert data["id"] == user.id
    assert data["username"] == "employee"
    assert data["displayName"] == "示例员工"
    assert data["status"] == "ENABLED"
    assert data["roles"] == [{"code": "employee", "name": "员工"}]
    assert data["permissions"] == EMPLOYEE_PERMISSIONS
    assert data["mustChangePassword"] is False
    assert data["version"] == 0
    assert data["createdAt"].endswith("Z")
    assert data["csrfToken"] == login_data["csrfToken"]
    assert data["sessionExpiresAt"] == login_data["sessionExpiresAt"]
    assert data["sessionExpiresAt"].endswith("Z")
    assert data["homePath"] == "/employee/dashboard"

    serialized = response.text
    assert TEST_PASSWORD not in serialized
    assert TEST_PASSWORD_HASH not in serialized
    assert session_token not in serialized
    assert PRE_CSRF_COOKIE_NAME not in serialized
    for forbidden in ("passwordHash", "password_hash", "sessionId", "session_id", "tokenHash"):
        assert forbidden not in serialized


@pytest.mark.parametrize(
    ("role_codes", "expected_home"),
    [
        (("admin",), "/admin/dashboard"),
        (("lecturer",), "/lecturer/dashboard"),
        (("employee",), "/employee/dashboard"),
        (("lecturer", "employee"), "/lecturer/dashboard"),
        (("admin", "employee"), "/admin/dashboard"),
    ],
)
def test_users_me_matches_login_permissions_and_home_path(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
    role_codes: Sequence[str],
    expected_home: str,
) -> None:
    _, login_data = authenticate(client, db, roles, role_codes=role_codes)
    assert login_data["homePath"] == expected_home

    data = me_data(client)

    assert data["permissions"] == login_data["user"]["permissions"]
    assert data["homePath"] == login_data["homePath"]
    assert data["roles"] == login_data["user"]["roles"]
    assert data["csrfToken"] == login_data["csrfToken"]
    assert len(data["permissions"]) == len(set(data["permissions"]))
    shared_fields = {
        key: value for key, value in data.items() if key in LOGIN_USER_FIELDS
    }
    assert shared_fields == login_data["user"]


def test_admin_only_account_has_no_learner_permissions(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    authenticate(client, db, roles, username="admin", role_codes=("admin",))

    data = me_data(client)

    assert not {"course:learn", "review:create", "quiz:take"}.intersection(data["permissions"])
    assert data["permissions"] == [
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
    ]
    assert data["homePath"] == "/admin/dashboard"


def test_unknown_role_code_grants_no_permission_and_lands_on_forbidden(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    guest = Role(id=str(uuid4()), code="guest", name="访客")
    db.add(guest)
    db.commit()
    roles["guest"] = guest

    authenticate(client, db, roles, username="guest-user", role_codes=("guest",))
    data = me_data(client)

    assert data["roles"] == [{"code": "guest", "name": "访客"}]
    assert data["permissions"] == []
    assert data["homePath"] == "/403"


def test_users_me_repeat_calls_do_not_rotate_session_or_csrf(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    _, login_data = authenticate(client, db, roles)
    csrf_token = login_data["csrfToken"]
    session_token = client.cookies.get(SESSION_COOKIE_NAME)
    assert session_token

    first = me_data(client)
    second = me_data(client)
    third = read_me(client)

    assert first["csrfToken"] == csrf_token
    assert second["csrfToken"] == csrf_token
    assert not third.headers.get_list("set-cookie")
    assert client.cookies.get(SESSION_COOKIE_NAME) == session_token

    row = session_row(db)
    db.refresh(row)
    assert row.revoked_at is None
    assert row.token_hash == security.token_hash(session_token)
    assert row.csrf_token_hash == security.token_hash(csrf_token)
    assert len(list(db.scalars(select(AuthSession)))) == 1


def test_profile_routes_require_authentication(client: TestClient) -> None:
    response = assert_error_envelope(read_me(client), 401, "UNAUTHENTICATED")
    assert response["data"] is None

    response = assert_error_envelope(
        client.patch("/api/v1/users/me", json={"displayName": "名字", "version": 0}),
        401,
        "UNAUTHENTICATED",
    )
    assert response["data"] is None


def test_profile_routes_reject_tampered_and_expired_sessions(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, login_data = authenticate(client, db, roles)
    session_token = client.cookies.get(SESSION_COOKIE_NAME)
    assert session_token
    row = session_row(db)

    client.cookies.clear()
    client.cookies.set(SESSION_COOKIE_NAME, security.random_token())
    assert_error_envelope(read_me(client), 401, "UNAUTHENTICATED")
    assert_error_envelope(
        patch_me(client, login_data["csrfToken"]),
        401,
        "UNAUTHENTICATED",
    )

    client.cookies.clear()
    client.cookies.set(SESSION_COOKIE_NAME, session_token)
    monkeypatch.setattr(security, "utc_now", lambda: row.expires_at + timedelta(seconds=1))
    assert_error_envelope(read_me(client), 401, "UNAUTHENTICATED")

    db.refresh(row)
    assert row.revoked_at is not None


def test_profile_routes_reject_session_of_disabled_account(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    user, login_data = authenticate(client, db, roles)

    user.status = "DISABLED"
    db.commit()

    payload = assert_error_envelope(read_me(client), 401, "UNAUTHENTICATED")
    assert payload["data"] is None

    assert_error_envelope(
        patch_me(client, login_data["csrfToken"]),
        401,
        "UNAUTHENTICATED",
    )

    db.refresh(user)
    assert user.display_name == "示例员工"
    assert user.version == 0
    row = session_row(db)
    db.refresh(row)
    assert row.revoked_at is not None


def test_patch_display_name_updates_only_name_and_version(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    user, login_data = authenticate(
        client,
        db,
        roles,
        username="employee",
        version=3,
    )
    csrf_token = login_data["csrfToken"]
    session_token = client.cookies.get(SESSION_COOKIE_NAME)
    assert session_token

    response = client.patch(
        "/api/v1/users/me",
        json={"displayName": "  新的显示名称  ", "version": 3},
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    assert not response.headers.get_list("set-cookie")
    payload = response.json()
    assert payload["requestId"] == response.headers["x-request-id"]
    data = payload["data"]
    assert set(data) == PROFILE_MODEL_FIELDS
    assert data["displayName"] == "新的显示名称"
    assert data["version"] == 4
    assert data["id"] == user.id
    assert data["username"] == "employee"
    assert data["status"] == "ENABLED"
    assert data["roles"] == [{"code": "employee", "name": "员工"}]
    assert data["permissions"] == EMPLOYEE_PERMISSIONS
    assert data["mustChangePassword"] is False
    assert data["createdAt"].endswith("Z")
    assert "csrfToken" not in data
    assert "passwordHash" not in response.text
    assert TEST_PASSWORD not in response.text

    db.refresh(user)
    assert user.display_name == "新的显示名称"
    assert user.version == 4
    assert user.password_hash == TEST_PASSWORD_HASH
    assert user.must_change_password is False

    # 资料更新不轮换会话，也不影响当前可用令牌。
    assert client.cookies.get(SESSION_COOKIE_NAME) == session_token
    row = session_row(db)
    db.refresh(row)
    assert row.revoked_at is None
    assert row.csrf_token_hash == security.token_hash(csrf_token)

    follow_up = me_data(client)
    assert follow_up["displayName"] == "新的显示名称"
    assert follow_up["version"] == 4
    assert follow_up["csrfToken"] == csrf_token


def test_patch_display_name_accepts_maximum_length(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    _, login_data = authenticate(client, db, roles)
    longest_name = "长" * DISPLAY_NAME_MAX_LENGTH

    response = client.patch(
        "/api/v1/users/me",
        json={"displayName": longest_name, "version": 0},
        headers={"X-CSRF-Token": login_data["csrfToken"]},
    )

    assert response.status_code == 200, response.text
    assert response.json()["data"]["displayName"] == longest_name
    assert response.json()["data"]["version"] == 1


def test_patch_display_name_version_conflict_returns_latest_version(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    user, login_data = authenticate(
        client,
        db,
        roles,
        username="employee",
        version=7,
    )

    # 模拟管理员并发编辑（P1 §15.5 会写入新值并递增 version）。
    user.display_name = "管理员调整后的名称"
    user.version = 8
    db.commit()

    response = client.patch(
        "/api/v1/users/me",
        json={"displayName": "我的新名字", "version": 7},
        headers={"X-CSRF-Token": login_data["csrfToken"]},
    )

    payload = assert_error_envelope(response, 409, "VERSION_CONFLICT")
    assert payload["data"] == {"version": 8}

    db.refresh(user)
    assert user.display_name == "管理员调整后的名称"
    assert user.version == 8

    latest = me_data(client)
    assert latest["version"] == 8
    assert latest["displayName"] == "管理员调整后的名称"

    retry = client.patch(
        "/api/v1/users/me",
        json={"displayName": "我的新名字", "version": latest["version"]},
        headers={"X-CSRF-Token": latest["csrfToken"]},
    )
    assert retry.status_code == 200, retry.text
    assert retry.json()["data"]["version"] == 9
    db.refresh(user)
    assert user.display_name == "我的新名字"
    assert user.version == 9


@pytest.mark.parametrize(
    "field",
    [
        "id",
        "username",
        "status",
        "roles",
        "permissions",
        "mustChangePassword",
        "createdAt",
        "password",
        "passwordHash",
        "csrfToken",
        "homePath",
    ],
)
def test_patch_rejects_fields_that_must_not_be_self_modified(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
    field: str,
) -> None:
    user, login_data = authenticate(client, db, roles)

    response = client.patch(
        "/api/v1/users/me",
        json={"displayName": "合法名称", "version": 0, field: "hacked"},
        headers={"X-CSRF-Token": login_data["csrfToken"]},
    )

    assert_validation_error(response, [field])
    db.refresh(user)
    assert user.display_name == "示例员工"
    assert user.version == 0


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({"version": 0}, id="missing-display-name"),
        pytest.param({"displayName": "新名字"}, id="missing-version"),
        pytest.param({}, id="empty-body"),
        pytest.param({"displayName": "", "version": 0}, id="blank-name"),
        pytest.param({"displayName": "   ", "version": 0}, id="whitespace-name"),
        pytest.param(
            {"displayName": "长" * (DISPLAY_NAME_MAX_LENGTH + 1), "version": 0},
            id="too-long",
        ),
        pytest.param({"displayName": 42, "version": 0}, id="non-string-name"),
        pytest.param({"displayName": None, "version": 0}, id="null-name"),
        pytest.param({"displayName": "新名字", "version": -1}, id="negative-version"),
        pytest.param({"displayName": "新名字", "version": "three"}, id="non-integer-version"),
    ],
)
def test_patch_rejects_invalid_request_bodies(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
    body: dict[str, Any],
) -> None:
    user, login_data = authenticate(client, db, roles)

    response = client.patch(
        "/api/v1/users/me",
        json=body,
        headers={"X-CSRF-Token": login_data["csrfToken"]},
    )

    assert_validation_error(response)
    db.refresh(user)
    assert user.display_name == "示例员工"
    assert user.version == 0


def test_patch_write_requires_session_bound_csrf(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    user, login_data = authenticate(client, db, roles)

    payload = assert_error_envelope(
        client.patch("/api/v1/users/me", json={"displayName": "改名", "version": 0}),
        403,
        "CSRF_TOKEN_MISSING",
    )
    assert payload["data"] is None

    assert_error_envelope(
        client.patch(
            "/api/v1/users/me",
            json={"displayName": "改名", "version": 0},
            headers={"X-CSRF-Token": "invalid"},
        ),
        403,
        "CSRF_TOKEN_INVALID",
    )

    # 会话与 CSRF 校验先于请求体校验：非法字段也要先被 CSRF 拦下。
    assert_error_envelope(
        client.patch(
            "/api/v1/users/me",
            json={"displayName": "改名", "version": 0, "status": "DISABLED"},
        ),
        403,
        "CSRF_TOKEN_MISSING",
    )

    db.refresh(user)
    assert user.display_name == "示例员工"
    assert user.version == 0

    ok = patch_me(client, login_data["csrfToken"], display_name="改名", version=0)
    assert ok.status_code == 200, ok.text


def test_force_change_password_whitelist_covers_profile_routes(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    user, login_data = authenticate(
        client,
        db,
        roles,
        username="employee",
        must_change_password=True,
    )
    csrf_token = login_data["csrfToken"]
    assert login_data["user"]["mustChangePassword"] is True
    assert login_data["homePath"] == "/employee/dashboard"

    assert me_data(client)["mustChangePassword"] is True

    assert_error_envelope(
        client.get("/api/v1/protected"),
        403,
        "FIRST_LOGIN_PASSWORD_CHANGE_REQUIRED",
    )
    assert_error_envelope(
        client.post("/api/v1/business", headers={"X-CSRF-Token": csrf_token}),
        403,
        "FIRST_LOGIN_PASSWORD_CHANGE_REQUIRED",
    )

    response = patch_me(client, csrf_token, display_name="改密前也可改名", version=0)
    assert response.status_code == 200, response.text
    assert response.json()["data"]["mustChangePassword"] is True
    db.refresh(user)
    assert user.display_name == "改密前也可改名"
    assert user.version == 1

    assert client.get("/api/v1/auth/csrf").status_code == 200

    response = client.post(
        "/api/v1/users/me/password",
        json={"currentPassword": TEST_PASSWORD, "newPassword": NEW_PASSWORD},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert response.status_code == 200, response.text
    new_csrf = response.json()["data"]["csrfToken"]

    assert client.get("/api/v1/protected").status_code == 200
    assert me_data(client)["mustChangePassword"] is False

    assert_error_envelope(
        patch_me(client, csrf_token, display_name="旧令牌改名", version=1),
        403,
        "CSRF_TOKEN_INVALID",
    )

    logout = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": new_csrf})
    assert logout.status_code == 200, logout.text
    assert_error_envelope(read_me(client), 401, "UNAUTHENTICATED")
