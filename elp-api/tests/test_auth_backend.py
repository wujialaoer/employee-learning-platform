from collections.abc import Iterator, Sequence
from datetime import datetime, timedelta
from typing import Annotated
from uuid import uuid4

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1.auth import _client_ip
from app.core import security
from app.core.config import Settings
from app.core.config import Settings as AppSettings
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models.role import Role
from app.models.session import AuthSession
from app.models.user import User
from app.services.auth import (
    LoginRateLimiter,
    home_path_for_permissions,
    login_rate_limiter,
    password_rate_limiter,
    permissions_for_roles,
)
from app.services.password import hash_password, password_policy_error, verify_password
from app.services.session import (
    PRE_CSRF_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    CurrentSession,
    get_current_session,
)

TEST_PASSWORD = "InitialPass123"
NEW_PASSWORD = "ChangedPass456"
TEST_PASSWORD_HASH = hash_password(TEST_PASSWORD)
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
        "admin": Role(
            id="00000000-0000-4000-8000-000000000001",
            code="admin",
            name="管理员",
        ),
        "lecturer": Role(
            id="00000000-0000-4000-8000-000000000002",
            code="lecturer",
            name="讲师",
        ),
        "employee": Role(
            id="00000000-0000-4000-8000-000000000003",
            code="employee",
            name="员工",
        ),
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
    password_rate_limiter.clear()
    with TestClient(application, base_url="https://testserver") as test_client:
        yield test_client
    login_rate_limiter.clear()
    password_rate_limiter.clear()


def seed_user(
    db: Session,
    roles: dict[str, Role],
    *,
    username: str = "employee",
    role_codes: Sequence[str] = ("employee",),
    status: str = "ENABLED",
    must_change_password: bool = True,
) -> User:
    user = User(
        id=str(uuid4()),
        username=username,
        password_hash=TEST_PASSWORD_HASH,
        display_name=f"示例 {username}",
        status=status,
        must_change_password=must_change_password,
        version=0,
        roles=[roles[code] for code in role_codes],
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def get_pre_csrf(client: TestClient) -> tuple[str, str]:
    response = client.get("/api/v1/auth/csrf")
    assert response.status_code == 200
    data = response.json()["data"]
    return data["csrfToken"], data["expiresAt"]


def login(
    client: TestClient,
    *,
    username: str = "employee",
    password: str = TEST_PASSWORD,
) -> tuple[str, object]:
    csrf_token, _ = get_pre_csrf(client)
    response = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
        headers={"X-CSRF-Token": csrf_token},
    )
    return csrf_token, response


def assert_error(response: Response, status_code: int, code: str) -> None:
    assert response.status_code == status_code
    payload = response.json()
    assert payload["code"] == code
    assert payload["data"] is None
    assert payload["requestId"] == response.headers["x-request-id"]
    assert response.headers["cache-control"] == "no-store"


def test_non_ascii_pre_csrf_is_rejected_without_encoding_errors() -> None:
    key = security.auth_key("test-only-secret")
    token = "é" * 80

    assert security.validate_pre_csrf_binding(token, token, key) is False
    assert security.consume_pre_csrf(token, key) is False


def test_pre_csrf_is_public_http_only_and_no_store(client: TestClient) -> None:
    token, expires_at = get_pre_csrf(client)

    assert token
    assert expires_at.endswith("Z")
    assert client.cookies.get(PRE_CSRF_COOKIE_NAME) == token
    response = client.get("/api/v1/auth/csrf")
    cookie_headers = response.headers.get_list("set-cookie")
    pre_csrf_cookie = next(value for value in cookie_headers if value.startswith("elp_pre_csrf="))
    assert "HttpOnly" in pre_csrf_cookie
    assert "Secure" in pre_csrf_cookie
    assert "SameSite=lax" in pre_csrf_cookie
    assert "Path=/" in pre_csrf_cookie
    assert response.headers["cache-control"] == "no-store"


def test_login_requires_csrf_header(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    seed_user(db, roles)
    get_pre_csrf(client)

    response = client.post(
        "/api/v1/auth/login",
        json={"username": "employee", "password": TEST_PASSWORD},
    )

    assert_error(response, 403, "CSRF_TOKEN_MISSING")


def test_login_rejects_mismatched_and_tampered_csrf(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    seed_user(db, roles)
    first_token, _ = get_pre_csrf(client)
    second_token, _ = get_pre_csrf(client)

    response = client.post(
        "/api/v1/auth/login",
        json={"username": "employee", "password": TEST_PASSWORD},
        headers={"X-CSRF-Token": first_token},
    )
    assert_error(response, 403, "CSRF_TOKEN_INVALID")

    response = client.post(
        "/api/v1/auth/login",
        json={"username": "employee", "password": TEST_PASSWORD},
        headers={"X-CSRF-Token": second_token[:-1] + ("A" if second_token[-1] != "A" else "B")},
    )
    assert_error(response, 403, "CSRF_TOKEN_INVALID")


def test_login_rejects_expired_pre_csrf(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seed_user(db, roles)
    token, expires_at = get_pre_csrf(client)
    expiry = datetime.fromisoformat(expires_at.replace("Z", "+00:00")).replace(tzinfo=None)
    monkeypatch.setattr(security, "utc_now", lambda: expiry + timedelta(seconds=1))

    response = client.post(
        "/api/v1/auth/login",
        json={"username": "employee", "password": TEST_PASSWORD},
        headers={"X-CSRF-Token": token},
    )

    assert_error(response, 403, "CSRF_TOKEN_INVALID")


def test_wrong_password_consumes_pre_csrf(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    """预登录 Token 一次性使用：密码错误也要消费，避免同一 Token 跨账号反复尝试。"""
    seed_user(db, roles)
    token, _ = get_pre_csrf(client)
    payload = {"username": "employee", "password": "WrongPass123"}
    headers = {"X-CSRF-Token": token}

    response = client.post("/api/v1/auth/login", json=payload, headers=headers)
    assert_error(response, 401, "INVALID_CREDENTIALS")

    response = client.post(
        "/api/v1/auth/login",
        json={"username": "employee", "password": TEST_PASSWORD},
        headers=headers,
    )
    assert_error(response, 403, "CSRF_TOKEN_INVALID")


def test_unknown_username_returns_generic_invalid_credentials(client: TestClient) -> None:
    _, response = login(client, username="missing-user")

    assert_error(response, 401, "INVALID_CREDENTIALS")


def test_disabled_account_is_rejected(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    seed_user(db, roles, status="DISABLED")

    _, response = login(client)

    assert_error(response, 403, "ACCOUNT_DISABLED")


def test_login_rate_limit_applies_to_account_and_ip(
    application: FastAPI,
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seed_user(db, roles, username="employee")
    seed_user(db, roles, username="lecturer", role_codes=("lecturer",))
    seed_user(db, roles, username="other", role_codes=("employee",))

    for _ in range(5):
        _, response = login(client, password="WrongPass123")
        assert_error(response, 401, "INVALID_CREDENTIALS")

    # 账号阈值（5 次/300s）命中：同 IP 与跨 IP 均拦截该账号。
    _, response = login(client)
    assert_error(response, 429, "RATE_LIMITED")
    assert response.headers["retry-after"]

    # 企业 NAT 场景：同 IP 阈值（60 次/300s）远高于单账号阈值，其他正常员工不被误锁。
    _, response = login(client, username="lecturer")
    assert response.status_code == 200

    with TestClient(
        application,
        base_url="https://testserver",
        client=("203.0.113.10", 50001),
    ) as other_ip_client:
        _, response = login(other_ip_client)
        assert_error(response, 429, "RATE_LIMITED")

        _, response = login(other_ip_client, username="other")
        assert response.status_code == 200

    # IP 阈值命中时拦截同 IP 的后续登录，同时不影响其他 IP。
    login_rate_limiter.clear()
    monkeypatch.setattr(login_rate_limiter, "_max_ip_attempts", 6)
    for idx in range(6):
        _, response = login(client, username=f"unknown-{idx}", password="WrongPass123")
        assert_error(response, 401, "INVALID_CREDENTIALS")
    _, response = login(client, username="other")
    assert_error(response, 429, "RATE_LIMITED")
    with TestClient(
        application,
        base_url="https://testserver",
        client=("203.0.113.11", 50002),
    ) as clean_ip_client:
        _, response = login(clean_ip_client, username="other")
        assert response.status_code == 200


def test_login_rotates_session_and_csrf_without_leaking_secrets(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    user = seed_user(db, roles)
    pre_csrf_token, response = login(client)

    assert response.status_code == 200
    data = response.json()["data"]
    assert set(data) == {"user", "csrfToken", "sessionExpiresAt", "homePath"}
    assert set(data["user"]) == {
        "id",
        "username",
        "displayName",
        "status",
        "roles",
        "permissions",
        "mustChangePassword",
        "version",
    }
    assert data["user"]["id"] == user.id
    assert data["user"]["roles"] == [{"code": "employee", "name": "员工"}]
    assert data["user"]["mustChangePassword"] is True
    assert data["homePath"] == "/employee/dashboard"
    assert data["sessionExpiresAt"].endswith("Z")
    assert data["csrfToken"] != pre_csrf_token
    assert response.headers["cache-control"] == "no-store"

    session_token = client.cookies.get(SESSION_COOKIE_NAME)
    assert session_token
    session_row = db.scalar(select(AuthSession))
    assert session_row is not None
    assert session_row.token_hash == security.token_hash(session_token)
    assert session_row.csrf_token_hash == security.token_hash(data["csrfToken"])
    assert session_row.token_hash != session_token
    assert session_row.csrf_token_hash != data["csrfToken"]
    assert session_row.created_at.tzinfo is None
    assert session_row.expires_at.tzinfo is None
    assert session_row.expires_at > session_row.created_at

    cookie_headers = response.headers.get_list("set-cookie")
    session_cookie = next(value for value in cookie_headers if value.startswith("elp_session="))
    assert "HttpOnly" in session_cookie
    assert "Secure" in session_cookie
    assert "SameSite=lax" in session_cookie
    assert "Path=/" in session_cookie
    cleared_pre_csrf = next(
        value for value in cookie_headers if value.startswith("elp_pre_csrf=")
    )
    assert "Max-Age=0" in cleared_pre_csrf
    assert client.cookies.get(PRE_CSRF_COOKIE_NAME) is None

    serialized = response.text
    assert TEST_PASSWORD not in serialized
    assert TEST_PASSWORD_HASH not in serialized
    assert session_token not in serialized
    assert "passwordHash" not in serialized
    assert "sessionId" not in serialized
    assert "tokenHash" not in serialized

    client.cookies.set(PRE_CSRF_COOKIE_NAME, pre_csrf_token)
    replay = client.post(
        "/api/v1/auth/login",
        json={"username": "employee", "password": TEST_PASSWORD},
        headers={"X-CSRF-Token": pre_csrf_token},
    )
    assert_error(replay, 403, "CSRF_TOKEN_INVALID")


@pytest.mark.parametrize(
    ("role_codes", "expected_home", "required_permissions", "forbidden_permissions"),
    [
        ("admin", "/admin/dashboard", ("course:audit", "stats:all"), ("course:learn",)),
        (
            "lecturer",
            "/lecturer/dashboard",
            ("course:learn", "course:manage:own"),
            ("course:manage:all",),
        ),
        ("employee", "/employee/dashboard", ("course:learn", "review:create"), ("course:audit",)),
        (
            "multi",
            "/lecturer/dashboard",
            ("course:learn", "course:manage:own", "review:create"),
            ("course:manage:all",),
        ),
    ],
)
def test_login_role_permissions_and_home_path(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
    role_codes: str,
    expected_home: str,
    required_permissions: Sequence[str],
    forbidden_permissions: Sequence[str],
) -> None:
    selected_roles = ("lecturer", "employee") if role_codes == "multi" else (role_codes,)
    seed_user(db, roles, role_codes=selected_roles)

    _, response = login(client)

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["homePath"] == expected_home
    assert set(required_permissions).issubset(data["user"]["permissions"])
    assert not set(forbidden_permissions).intersection(data["user"]["permissions"])
    assert len(data["user"]["permissions"]) == len(set(data["user"]["permissions"]))


def test_permission_union_does_not_grant_admin_learner_access() -> None:
    admin_permissions = permissions_for_roles(["admin"])
    multi_permissions = permissions_for_roles(["admin", "employee"])

    assert "course:learn" not in admin_permissions
    assert "course:learn" in multi_permissions
    assert "course:audit" in multi_permissions
    assert home_path_for_permissions(admin_permissions) == "/admin/dashboard"
    assert home_path_for_permissions(multi_permissions) == "/admin/dashboard"
    assert home_path_for_permissions(permissions_for_roles(["unknown"])) == "/403"


def test_session_dependency_recovers_csrf_without_rotation(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    seed_user(db, roles, must_change_password=False)
    _, response = login(client)
    csrf_token = response.json()["data"]["csrfToken"]
    session_token = client.cookies.get(SESSION_COOKIE_NAME)

    first = client.get("/api/v1/users/me")
    second = client.get("/api/v1/users/me")

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["data"]["csrfToken"] == csrf_token
    assert second.json()["data"]["csrfToken"] == csrf_token
    assert client.cookies.get(SESSION_COOKIE_NAME) == session_token
    session_row = db.scalar(select(AuthSession))
    assert session_row is not None
    assert session_row.csrf_token_hash == security.token_hash(csrf_token)


def test_authenticated_write_requires_valid_session_csrf(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    seed_user(db, roles, must_change_password=False)
    _, response = login(client)
    csrf_token = response.json()["data"]["csrfToken"]

    response = client.post("/api/v1/business")
    assert_error(response, 403, "CSRF_TOKEN_MISSING")

    response = client.post("/api/v1/business", headers={"X-CSRF-Token": "invalid"})
    assert_error(response, 403, "CSRF_TOKEN_INVALID")

    response = client.post("/api/v1/business", headers={"X-CSRF-Token": csrf_token})
    assert response.status_code == 200


def test_logout_revokes_session_and_clears_cookie(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    seed_user(db, roles, must_change_password=False)
    _, response = login(client)
    csrf_token = response.json()["data"]["csrfToken"]
    old_session_token = client.cookies.get(SESSION_COOKIE_NAME)
    assert old_session_token

    response = client.post("/api/v1/auth/logout")
    assert_error(response, 403, "CSRF_TOKEN_MISSING")

    response = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": "invalid"})
    assert_error(response, 403, "CSRF_TOKEN_INVALID")

    response = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_token})
    assert response.status_code == 200
    assert response.json()["data"] == {"loggedOut": True}
    assert response.headers["cache-control"] == "no-store"
    assert client.cookies.get(SESSION_COOKIE_NAME) is None
    session_row = db.scalar(select(AuthSession))
    assert session_row is not None
    assert session_row.revoked_at is not None

    client.cookies.clear()
    client.cookies.set(SESSION_COOKIE_NAME, old_session_token)
    response = client.get("/api/v1/protected")
    assert_error(response, 401, "UNAUTHENTICATED")


def test_logout_requires_an_authenticated_session(client: TestClient) -> None:
    response = client.post("/api/v1/auth/logout")

    assert_error(response, 401, "UNAUTHENTICATED")


def test_expired_session_is_rejected(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seed_user(db, roles, must_change_password=False)
    _, response = login(client)
    session_row = db.scalar(select(AuthSession))
    assert session_row is not None
    monkeypatch.setattr(security, "utc_now", lambda: session_row.expires_at + timedelta(seconds=1))

    response = client.get("/api/v1/protected")

    assert_error(response, 401, "UNAUTHENTICATED")
    db.refresh(session_row)
    assert session_row.revoked_at is not None


def test_password_change_revokes_all_old_sessions_and_rotates_current(
    application: FastAPI,
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    user = seed_user(db, roles)
    _, response = login(client)
    old_csrf = response.json()["data"]["csrfToken"]
    old_current_token = client.cookies.get(SESSION_COOKIE_NAME)
    assert old_current_token

    with TestClient(
        application,
        base_url="https://testserver",
        client=("203.0.113.20", 50002),
    ) as second_client:
        _, second_response = login(second_client)
        assert second_response.status_code == 200
        old_other_token = second_client.cookies.get(SESSION_COOKIE_NAME)
        assert old_other_token

        response = client.post(
            "/api/v1/users/me/password",
            json={"currentPassword": TEST_PASSWORD, "newPassword": NEW_PASSWORD},
            headers={"X-CSRF-Token": old_csrf},
        )

        assert response.status_code == 200
        data = response.json()["data"]
        assert set(data) == {"csrfToken", "sessionExpiresAt", "mustChangePassword"}
        assert data["mustChangePassword"] is False
        assert data["csrfToken"] != old_csrf
        assert data["sessionExpiresAt"].endswith("Z")
        assert response.headers["cache-control"] == "no-store"
        new_current_token = client.cookies.get(SESSION_COOKIE_NAME)
        assert new_current_token
        assert new_current_token != old_current_token

        db.refresh(user)
        assert user.must_change_password is False
        assert user.version == 1
        assert verify_password(NEW_PASSWORD, user.password_hash)
        assert not verify_password(TEST_PASSWORD, user.password_hash)
        session_rows = list(db.scalars(select(AuthSession).order_by(AuthSession.created_at)))
        assert len(session_rows) == 3
        assert sum(row.revoked_at is not None for row in session_rows) == 2
        assert sum(row.revoked_at is None for row in session_rows) == 1

        response = second_client.get("/api/v1/protected")
        assert_error(response, 401, "UNAUTHENTICATED")

        client.cookies.clear()
        client.cookies.set(SESSION_COOKIE_NAME, old_current_token)
        response = client.get("/api/v1/protected")
        assert_error(response, 401, "UNAUTHENTICATED")

        client.cookies.clear()
        client.cookies.set(SESSION_COOKIE_NAME, new_current_token)
        response = client.get("/api/v1/protected")
        assert response.status_code == 200

        client.cookies.clear()
        client.cookies.set(SESSION_COOKIE_NAME, old_other_token)
        response = client.get("/api/v1/protected")
        assert_error(response, 401, "UNAUTHENTICATED")


def test_password_change_validates_current_password_and_policy(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    seed_user(db, roles)
    _, response = login(client)
    csrf_token = response.json()["data"]["csrfToken"]
    headers = {"X-CSRF-Token": csrf_token}

    response = client.post(
        "/api/v1/users/me/password",
        json={"currentPassword": "WrongPass123", "newPassword": NEW_PASSWORD},
        headers=headers,
    )
    assert_error(response, 400, "VALIDATION_ERROR")
    assert response.json()["errors"][0]["field"] == "currentPassword"

    response = client.post(
        "/api/v1/users/me/password",
        json={"currentPassword": TEST_PASSWORD, "newPassword": "onlyletters"},
        headers=headers,
    )
    assert_error(response, 400, "VALIDATION_ERROR")
    assert response.json()["errors"][0]["field"] == "newPassword"

    response = client.post(
        "/api/v1/users/me/password",
        json={"currentPassword": TEST_PASSWORD, "newPassword": "Ab1"},
        headers=headers,
    )
    assert response.status_code == 400
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert response.json()["errors"][0]["field"] == "newPassword"

    session_row = db.scalar(select(AuthSession))
    assert session_row is not None
    assert session_row.revoked_at is None


def test_password_change_rejects_reusing_current_password(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    user = seed_user(db, roles)
    _, response = login(client)
    csrf_token = response.json()["data"]["csrfToken"]

    response = client.post(
        "/api/v1/users/me/password",
        json={"currentPassword": TEST_PASSWORD, "newPassword": TEST_PASSWORD},
        headers={"X-CSRF-Token": csrf_token},
    )

    assert_error(response, 400, "VALIDATION_ERROR")
    assert response.json()["errors"][0]["field"] == "newPassword"
    db.refresh(user)
    assert user.must_change_password is True


def test_password_change_rate_limits_repeated_failures(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    seed_user(db, roles)
    _, response = login(client)
    csrf_token = response.json()["data"]["csrfToken"]

    for _ in range(5):
        response = client.post(
            "/api/v1/users/me/password",
            json={"currentPassword": "WrongPass123", "newPassword": NEW_PASSWORD},
            headers={"X-CSRF-Token": csrf_token},
        )
        assert_error(response, 400, "VALIDATION_ERROR")

    response = client.post(
        "/api/v1/users/me/password",
        json={"currentPassword": "WrongPass123", "newPassword": NEW_PASSWORD},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert_error(response, 429, "RATE_LIMITED")
    assert int(response.headers["retry-after"]) >= 1


def test_force_change_password_whitelist(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    from app.services.session import _FORCE_CHANGE_ALLOWED

    assert set(_FORCE_CHANGE_ALLOWED) == {
        ("GET", "/auth/csrf"),
        ("GET", "/users/me"),
        ("POST", "/users/me/password"),
        ("POST", "/auth/logout"),
    }
    seed_user(db, roles, must_change_password=True)
    _, response = login(client)
    csrf_token = response.json()["data"]["csrfToken"]

    response = client.get("/api/v1/protected")
    assert_error(response, 403, "FIRST_LOGIN_PASSWORD_CHANGE_REQUIRED")

    response = client.post("/api/v1/business")
    assert_error(response, 403, "FIRST_LOGIN_PASSWORD_CHANGE_REQUIRED")

    assert client.get("/api/v1/users/me").status_code == 200
    assert client.get("/api/v1/auth/csrf").status_code == 200

    response = client.post(
        "/api/v1/users/me/password",
        json={"currentPassword": TEST_PASSWORD, "newPassword": NEW_PASSWORD},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert response.status_code == 200
    new_csrf = response.json()["data"]["csrfToken"]
    assert client.get("/api/v1/protected").status_code == 200

    response = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": new_csrf})
    assert response.status_code == 200


def test_force_change_password_allows_logout(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    seed_user(db, roles, must_change_password=True)
    _, response = login(client)

    response = client.post(
        "/api/v1/auth/logout",
        headers={"X-CSRF-Token": response.json()["data"]["csrfToken"]},
    )

    assert response.status_code == 200


def test_argon2id_and_password_policy() -> None:
    encoded_hash = hash_password("ValidPassword1")

    assert encoded_hash.startswith("$argon2id$")
    assert verify_password("ValidPassword1", encoded_hash)
    assert not verify_password("ValidPassword2", encoded_hash)
    assert not verify_password("ValidPassword1", "not-a-valid-hash")
    assert password_policy_error("ValidPassword1") is None
    assert password_policy_error("short1") is not None
    assert password_policy_error("onlyletters") is not None


def test_auth_routes_and_error_handler_are_registered_in_main_app(client: TestClient) -> None:
    response = client.get("/api/v1/auth/csrf")
    assert response.status_code == 200
    assert response.json()["data"]["csrfToken"]

    response = client.post(
        "/api/v1/auth/login",
        json={"username": "employee", "password": TEST_PASSWORD},
    )
    assert_error(response, 403, "CSRF_TOKEN_MISSING")
    assert password_policy_error("12345678") is not None
    assert password_policy_error("A1" * 33) is not None


def test_login_rate_limiter_record_success_does_not_accumulate() -> None:
    """D-045 M1：成功登录不得计入爆破窗口，避免 NAT 多用户被误锁。"""
    limiter = LoginRateLimiter(max_attempts=3, window_seconds=300)
    for _ in range(3):
        assert limiter.check("user-a", "10.0.0.1") is None
        limiter.record_success("user-a", "10.0.0.1")
    assert limiter.check("user-a", "10.0.0.1") is None

    # 失败仍然正常累计并触发锁定。
    for _ in range(3):
        assert limiter.check("user-b", "10.0.0.2") is None
    retry_after = limiter.check("user-b", "10.0.0.2")
    assert retry_after is not None and retry_after >= 1


def test_login_rate_limiter_and_replay_store_enforce_capacity_bounds() -> None:
    """AUD-P1-01：内存限流表与预登录 CSRF 防重放表均有容量上限，防扫描 OOM。"""
    limiter = LoginRateLimiter(
        max_attempts=5, max_ip_attempts=60, window_seconds=300, max_entries=6
    )
    for i in range(20):
        assert limiter.check(f"user-{i}", f"10.0.0.{i}") is None
    assert len(limiter._attempts) <= 6

    store = security._PreCSRFReplayStore(max_entries=5)
    for i in range(12):
        assert store.consume(f"token-{i}", expires_epoch=9_999_999_999, now_epoch=100)
    assert len(store._consumed) <= 5


def _request_with_headers(headers: list[tuple[bytes, bytes]], client: tuple[str, int]) -> object:
    from starlette.requests import Request

    return Request(
        scope={
            "type": "http",
            "method": "POST",
            "path": "/api/v1/auth/login",
            "headers": headers,
            "client": client,
            "query_string": b"",
        }
    )


def test_client_ip_prefers_x_real_ip_over_spoofable_xff() -> None:
    """D-045 M1：信任代理时优先取 Nginx 覆盖写入的 X-Real-IP。"""
    settings = AppSettings(
        app_env="test", trust_proxy_headers=True, forwarded_allow_ips="10.0.0.0/8"
    )
    both = _request_with_headers(
        [(b"x-forwarded-for", b"1.1.1.1, 2.2.2.2"), (b"x-real-ip", b"3.3.3.3")],
        ("10.0.0.9", 1234),
    )
    assert _client_ip(both, settings) == "3.3.3.3"

    only_xff = _request_with_headers(
        [(b"x-forwarded-for", b"1.1.1.1, 2.2.2.2")], ("10.0.0.9", 1234)
    )
    assert _client_ip(only_xff, settings) == "1.1.1.1"

    direct = _request_with_headers([], ("10.0.0.9", 1234))
    assert _client_ip(direct, AppSettings(app_env="test")) == "10.0.0.9"
