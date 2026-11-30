"""P0-04A 分类接口契约测试（API 设计 §2.3、§2.6、§3.1、§5.2、§7、§16）。

应用与数据库都在本模块内局部创建：FastAPI 由 `create_app` 生成后只额外注册分类路由，
认证与统一 AuthError 处理器复用 P0-01A；持久化使用一次性 MariaDB 13.0.2 隔离测试库
`elp_w3a_test`（`DATABASE_URL` 环境变量），名称唯一、非负排序和乐观锁全部走真实
canonical 约束，不用 SQLite 模拟。连接前先校验目标库名，绝不触碰 `elp` 或 `elp_demo_test`。
路由注册（router.py）由主代理集成，本模块只验证路由挂载后的行为。
"""

import os
from collections.abc import Iterator, Sequence
from typing import Any
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import Engine, create_engine, event, make_url, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.api.v1 import categories as categories_api
from app.core.config import Settings
from app.db.session import get_db
from app.db.sql_baseline import execute_baseline
from app.main import create_app
from app.models.category import CourseCategory
from app.models.role import Role
from app.models.user import User
from app.services.auth import login_rate_limiter
from app.services.password import hash_password

TEST_DATABASE_NAME = "elp_w3a_test"
DEFAULT_TEST_DATABASE_URL = (
    f"mariadb+pymysql://root@127.0.0.1:13306/{TEST_DATABASE_NAME}?charset=utf8mb4"
)
TEST_PASSWORD = "InitialPass123"
TEST_PASSWORD_HASH = hash_password(TEST_PASSWORD)

# API §5.2 分类模型字段，接口不得输出之外的列。
CATEGORY_FIELDS = {
    "id",
    "name",
    "sortOrder",
    "enabled",
    "courseCount",
    "version",
    "createdAt",
}

ROLE_SEEDS = {
    "admin": ("00000000-0000-4000-8000-000000000001", "管理员"),
    "lecturer": ("00000000-0000-4000-8000-000000000002", "讲师"),
    "employee": ("00000000-0000-4000-8000-000000000003", "员工"),
}

# 清理顺序无关（先关外键检查），覆盖全部 canonical 业务表，视图不受 TRUNCATE 影响。
CLEANUP_TABLES = (
    "ai_question_logs",
    "course_audit_records",
    "course_categories",
    "course_chapters",
    "course_comment_moderation_records",
    "course_comments",
    "course_learning_records",
    "course_ratings",
    "courses",
    "idempotency_keys",
    "learning_assist_contents",
    "learning_sessions",
    "media_jobs",
    "operation_logs",
    "progress_events",
    "quiz_answers",
    "quiz_attempts",
    "quiz_options",
    "quiz_questions",
    "quizzes",
    "roles",
    "sessions",
    "user_roles",
    "users",
    "video_progress",
)


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    url = os.environ.get("DATABASE_URL") or DEFAULT_TEST_DATABASE_URL
    parsed = make_url(url)
    if parsed.database != TEST_DATABASE_NAME or not parsed.drivername.startswith("mariadb"):
        raise RuntimeError(
            f"P0-04A tests must target the isolated MariaDB {TEST_DATABASE_NAME} database, "
            f"got {parsed.render_as_string(hide_password=False)}"
        )
    test_engine = create_engine(url, pool_pre_ping=True)
    with test_engine.begin() as connection:
        existing = connection.exec_driver_sql("SHOW TABLES LIKE 'course_categories'").first()
        if existing is None:
            execute_baseline(connection)
    try:
        yield test_engine
    finally:
        test_engine.dispose()


@pytest.fixture
def database(engine: Engine) -> Iterator[sessionmaker[Session]]:
    with engine.begin() as connection:
        connection.exec_driver_sql("SET FOREIGN_KEY_CHECKS = 0")
        for table in CLEANUP_TABLES:
            connection.exec_driver_sql(f"TRUNCATE TABLE `{table}`")
        connection.exec_driver_sql("SET FOREIGN_KEY_CHECKS = 1")
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as session:
        session.add_all(
            Role(id=role_id, code=code, name=name)
            for code, (role_id, name) in ROLE_SEEDS.items()
        )
        session.commit()
    yield factory


@pytest.fixture
def db(database: sessionmaker[Session]) -> Iterator[Session]:
    with database() as session:
        yield session


@pytest.fixture
def roles(db: Session) -> dict[str, Role]:
    rows = {role.code: role for role in db.scalars(select(Role))}
    assert set(rows) == set(ROLE_SEEDS)
    return rows


@pytest.fixture
def application(database: sessionmaker[Session]) -> FastAPI:
    settings = Settings(
        app_env="test",
        minio_secret_key="unit-test-only-auth-signing-secret",
        session_cookie_secure=True,
        session_cookie_samesite="lax",
        session_ttl_seconds=3600,
        trusted_hosts=["testserver", "localhost", "127.0.0.1"],
        cors_allowed_origins=["http://localhost:5173"],
    )
    application = create_app(settings)
    application.include_router(categories_api.router, prefix="/api/v1")

    def override_get_db() -> Iterator[Session]:
        with database() as session:
            yield session

    application.dependency_overrides[get_db] = override_get_db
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
    username: str,
    role_codes: Sequence[str] = ("employee",),
    must_change_password: bool = False,
) -> User:
    user = User(
        id=str(uuid4()),
        username=username,
        password_hash=TEST_PASSWORD_HASH,
        display_name=username,
        status="ENABLED",
        must_change_password=must_change_password,
        version=0,
        roles=[roles[code] for code in role_codes],
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def login(client: TestClient, *, username: str) -> dict[str, Any]:
    csrf_response = client.get("/api/v1/auth/csrf")
    assert csrf_response.status_code == 200
    pre_csrf: str = csrf_response.json()["data"]["csrfToken"]
    response = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": TEST_PASSWORD},
        headers={"X-CSRF-Token": pre_csrf},
    )
    assert response.status_code == 200, response.text
    data: dict[str, Any] = response.json()["data"]
    return data


def authenticate(client: TestClient, db: Session, roles: dict[str, Role], **kwargs: Any) -> str:
    user = seed_user(db, roles, **kwargs)
    return login(client, username=user.username)["csrfToken"]


def admin_client(client: TestClient, db: Session, roles: dict[str, Role]) -> str:
    return authenticate(client, db, roles, username="cat-admin", role_codes=("admin",))


def employee_client(client: TestClient, db: Session, roles: dict[str, Role]) -> str:
    return authenticate(client, db, roles, username="cat-employee", role_codes=("employee",))


def create_category(
    client: TestClient,
    csrf_token: str,
    *,
    name: str,
    sort_order: int = 10,
    enabled: bool = True,
) -> Response:
    return client.post(
        "/api/v1/admin/categories",
        json={"name": name, "sortOrder": sort_order, "enabled": enabled},
        headers={"X-CSRF-Token": csrf_token},
    )


def seed_category(
    db: Session,
    *,
    name: str,
    sort_order: int = 10,
    enabled: bool = True,
    version: int = 0,
) -> CourseCategory:
    row = CourseCategory(name=name, sort_order=sort_order, enabled=enabled, version=version)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def seed_course(db: Session, *, lecturer_id: str, category_id: str, title: str) -> str:
    course_id = str(uuid4())
    db.execute(
        text(
            "INSERT INTO courses (id, lecturer_id, category_id, title, summary, status)"
            " VALUES (:id, :lecturer_id, :category_id, :title, :summary, 'DRAFT')"
        ),
        {
            "id": course_id,
            "lecturer_id": lecturer_id,
            "category_id": category_id,
            "title": title,
            "summary": "分类关联的历史课程",
        },
    )
    db.commit()
    return course_id


def reload(db: Session) -> None:
    """结束测试会话当前 REPEATABLE READ 快照，使后续 SELECT 能看到请求进程写入的数据。"""
    db.rollback()


def list_categories(client: TestClient) -> list[dict[str, Any]]:
    response = client.get("/api/v1/categories")
    assert response.status_code == 200, response.text
    items: list[dict[str, Any]] = response.json()["data"]
    return items


def list_admin_categories(client: TestClient) -> list[dict[str, Any]]:
    response = client.get("/api/v1/admin/categories")
    assert response.status_code == 200, response.text
    items: list[dict[str, Any]] = response.json()["data"]
    return items


def assert_envelope_ok(response: Response, cache_control: str | None = None) -> Any:
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["code"] == "OK"
    assert payload["message"] == "success"
    assert payload["requestId"] == response.headers["x-request-id"]
    if cache_control is not None:
        assert response.headers["cache-control"] == cache_control
    return payload["data"]


def assert_error_envelope(
    response: Response,
    status_code: int,
    code: str,
    *,
    errors: Sequence[str] | None = None,
) -> dict[str, Any]:
    assert response.status_code == status_code, response.text
    payload = response.json()
    assert payload["code"] == code
    assert payload["requestId"] == response.headers["x-request-id"]
    assert response.headers["cache-control"] == "no-store"
    if errors is not None:
        assert [item["field"] for item in payload["errors"] or []] == list(errors)
    return payload


# ---------------------------------------------------------------------------
# 认证与授权
# ---------------------------------------------------------------------------


def test_category_endpoints_require_authentication(client: TestClient) -> None:
    assert_error_envelope(client.get("/api/v1/categories"), 401, "UNAUTHENTICATED")
    assert_error_envelope(client.get("/api/v1/admin/categories"), 401, "UNAUTHENTICATED")
    assert_error_envelope(
        client.post("/api/v1/admin/categories", json={"name": "x", "sortOrder": 1}),
        401,
        "UNAUTHENTICATED",
    )


def test_admin_category_routes_require_category_manage_permission(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    csrf_token = employee_client(client, db, roles)

    assert_error_envelope(client.get("/api/v1/admin/categories"), 403, "FORBIDDEN")
    assert_error_envelope(
        create_category(client, csrf_token, name="员工建分类"),
        403,
        "FORBIDDEN",
    )
    assert_error_envelope(
        client.patch(
            "/api/v1/admin/categories/does-not-exist",
            json={"sortOrder": 5, "version": 0},
            headers={"X-CSRF-Token": csrf_token},
        ),
        403,
        "FORBIDDEN",
    )
    # 授权检查在存在性检查之前：他人不可见分类也不泄露 404。
    reload(db)
    assert db.scalar(select(CourseCategory)) is None
    # 员工仍可使用学员侧列表。
    assert list_categories(client) == []


def test_lecturer_without_category_manage_is_treated_as_learner(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    authenticate(client, db, roles, username="cat-lecturer", role_codes=("lecturer",))
    seed_category(db, name="技能", sort_order=5)

    assert_error_envelope(client.get("/api/v1/admin/categories"), 403, "FORBIDDEN")
    assert [item["name"] for item in list_categories(client)] == ["技能"]


def test_categories_blocked_for_force_change_password_users(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    authenticate(
        client,
        db,
        roles,
        username="cat-forced",
        role_codes=("employee",),
        must_change_password=True,
    )

    assert_error_envelope(
        client.get("/api/v1/categories"), 403, "FIRST_LOGIN_PASSWORD_CHANGE_REQUIRED"
    )


# ---------------------------------------------------------------------------
# GET /categories 与 GET /admin/categories
# ---------------------------------------------------------------------------


def test_categories_lists_enabled_only_sorted_and_camel_cased(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    csrf_token = admin_client(client, db, roles)
    assert create_category(client, csrf_token, name="通用素养", sort_order=20).status_code == 200
    assert create_category(client, csrf_token, name="安全合规", sort_order=10).status_code == 200
    disabled = create_category(client, csrf_token, name="已停用", sort_order=1, enabled=False)
    assert disabled.status_code == 200
    assert create_category(client, csrf_token, name="并列A", sort_order=10).status_code == 200

    response = client.get("/api/v1/categories")
    data = assert_envelope_ok(response, cache_control="private, no-cache")

    names = [item["name"] for item in data]
    assert names == ["安全合规", "并列A", "通用素养"]
    assert "已停用" not in names
    for item in data:
        assert set(item) == CATEGORY_FIELDS
        assert item["enabled"] is True
        assert item["createdAt"].endswith("Z")
        assert item["courseCount"] == 0
    assert data[0]["sortOrder"] == 10


def test_admin_categories_lists_all_with_no_store(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    csrf_token = admin_client(client, db, roles)
    assert create_category(client, csrf_token, name="启用的", sort_order=2).status_code == 200
    assert (
        create_category(client, csrf_token, name="停用的", sort_order=1, enabled=False).status_code
        == 200
    )

    data = assert_envelope_ok(
        client.get("/api/v1/admin/categories"),
        cache_control="no-store",
    )

    assert [(item["name"], item["enabled"]) for item in data] == [
        ("停用的", False),
        ("启用的", True),
    ]
    for item in data:
        assert set(item) == CATEGORY_FIELDS


def test_category_listing_avoids_n_plus_one_queries(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
    engine: Engine,
) -> None:
    csrf_token = admin_client(client, db, roles)
    for index in range(6):
        created = create_category(client, csrf_token, name=f"批量{index}", sort_order=index)
        assert created.status_code == 200

    statements: list[str] = []

    def record(
        conn: Any, cursor: Any, statement: str, parameters: Any, context: Any, executemany: Any
    ) -> None:
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        assert len(list_categories(client)) == 6
    finally:
        event.remove(engine, "before_cursor_execute", record)

    # 会话/用户/角色查询固定为 3 条，再加分类查询 1 条和分组聚合 1 条；与分类数量无关。
    assert len(statements) <= 5, statements


# ---------------------------------------------------------------------------
# POST /admin/categories
# ---------------------------------------------------------------------------


def test_create_category_returns_full_model_at_version_zero(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    csrf_token = admin_client(client, db, roles)

    data = assert_envelope_ok(
        create_category(client, csrf_token, name="  职业技能  ", sort_order=20),
        cache_control="no-store",
    )

    assert data["name"] == "职业技能"
    assert data["sortOrder"] == 20
    assert data["enabled"] is True
    assert data["courseCount"] == 0
    assert data["version"] == 0
    assert data["createdAt"].endswith("Z")

    reload(db)
    row = db.scalar(select(CourseCategory).where(CourseCategory.name == "职业技能"))
    assert row is not None
    assert row.version == 0

    omitted = client.post(
        "/api/v1/admin/categories",
        json={"name": "默认启用", "sortOrder": 5},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert omitted.status_code == 200, omitted.text
    assert omitted.json()["data"]["enabled"] is True
    reload(db)
    defaults = db.scalar(select(CourseCategory).where(CourseCategory.name == "默认启用"))
    assert defaults is not None and defaults.enabled is True


@pytest.mark.parametrize(
    ("body", "expected_fields"),
    [
        pytest.param({"sortOrder": 10}, ["name"], id="missing-name"),
        pytest.param({"name": "职业技能"}, ["sortOrder"], id="missing-sort-order"),
        pytest.param({"name": "", "sortOrder": 10}, ["name"], id="blank-name"),
        pytest.param({"name": "   ", "sortOrder": 10}, ["name"], id="whitespace-name"),
        pytest.param({"name": "长" * 51, "sortOrder": 10}, ["name"], id="name-too-long"),
        pytest.param({"name": "职业技能", "sortOrder": -1}, ["sortOrder"], id="negative-sort"),
        pytest.param(
            {"name": "职业技能", "sortOrder": 10, "version": 0},
            ["version"],
            id="version-not-accepted",
        ),
        pytest.param(
            {"name": "职业技能", "sortOrder": 10, "enabled": "maybe"},
            ["enabled"],
            id="non-boolean-enabled",
        ),
    ],
)
def test_create_category_rejects_invalid_bodies(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
    body: dict[str, Any],
    expected_fields: Sequence[str],
) -> None:
    csrf_token = admin_client(client, db, roles)

    response = client.post(
        "/api/v1/admin/categories",
        json=body,
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 400, response.text
    payload = response.json()
    assert payload["code"] == "VALIDATION_ERROR"
    assert {item["field"] for item in payload["errors"]} == set(expected_fields)
    reload(db)
    assert db.scalar(select(CourseCategory)) is None


def test_create_category_rejects_duplicate_name_with_real_unique_key(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    csrf_token = admin_client(client, db, roles)
    assert create_category(client, csrf_token, name="唯一名", sort_order=10).status_code == 200

    payload = assert_error_envelope(
        create_category(client, csrf_token, name="唯一名", sort_order=99),
        400,
        "VALIDATION_ERROR",
        errors=["name"],
    )
    assert payload["data"] is None

    reload(db)
    rows = list(db.scalars(select(CourseCategory)))
    assert len(rows) == 1
    assert rows[0].sort_order == 10


def test_category_writes_require_session_bound_csrf(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    csrf_token = admin_client(client, db, roles)

    assert_error_envelope(
        client.post(
            "/api/v1/admin/categories",
            json={"name": "无CSRF", "sortOrder": 1},
        ),
        403,
        "CSRF_TOKEN_MISSING",
    )
    assert_error_envelope(
        client.post(
            "/api/v1/admin/categories",
            json={"name": "坏CSRF", "sortOrder": 1},
            headers={"X-CSRF-Token": "not-the-token"},
        ),
        403,
        "CSRF_TOKEN_INVALID",
    )
    reload(db)
    assert db.scalar(select(CourseCategory)) is None
    assert create_category(client, csrf_token, name="合法CSRF").status_code == 200


# ---------------------------------------------------------------------------
# PATCH /admin/categories/{categoryId}
# ---------------------------------------------------------------------------


def patch_category(
    client: TestClient, csrf_token: str, category_id: str, body: dict[str, Any]
) -> Response:
    return client.patch(
        f"/api/v1/admin/categories/{category_id}",
        json=body,
        headers={"X-CSRF-Token": csrf_token},
    )


def test_patch_updates_each_field_and_bumps_version(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    csrf_token = admin_client(client, db, roles)
    row = seed_category(db, name="初始", sort_order=10)

    renamed = assert_envelope_ok(
        patch_category(client, csrf_token, row.id, {"name": "新名", "version": 0})
    )
    assert renamed["name"] == "新名"
    assert renamed["sortOrder"] == 10
    assert renamed["version"] == 1

    reordered = assert_envelope_ok(
        patch_category(client, csrf_token, row.id, {"sortOrder": 3, "version": 1})
    )
    assert reordered["sortOrder"] == 3
    assert reordered["enabled"] is True
    assert reordered["version"] == 2

    disabled = assert_envelope_ok(
        patch_category(client, csrf_token, row.id, {"enabled": False, "version": 2})
    )
    assert disabled["enabled"] is False
    assert disabled["version"] == 3
    assert disabled["name"] == "新名"

    reload(db)
    db.refresh(row)
    assert (row.name, row.sort_order, row.enabled, row.version) == ("新名", 3, False, 3)

    assert list_categories(client) == []
    admin_items = list_admin_categories(client)
    assert [item["enabled"] for item in admin_items] == [False]


def test_patch_rejects_stale_version_and_returns_latest(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    csrf_token = admin_client(client, db, roles)
    row = seed_category(db, name="版本", sort_order=10, version=7)

    payload = assert_error_envelope(
        patch_category(client, csrf_token, row.id, {"sortOrder": 5, "version": 6}),
        409,
        "VERSION_CONFLICT",
    )
    assert payload["data"] == {"version": 7}

    reload(db)
    db.refresh(row)
    assert row.sort_order == 10
    assert row.version == 7

    ok = assert_envelope_ok(
        patch_category(client, csrf_token, row.id, {"sortOrder": 5, "version": 7})
    )
    assert ok["version"] == 8
    assert ok["sortOrder"] == 5


def test_patch_rejects_missing_version_and_invalid_fields(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    csrf_token = admin_client(client, db, roles)
    row = seed_category(db, name="校验", sort_order=10)

    assert_error_envelope(
        patch_category(client, csrf_token, row.id, {"name": "改名"}),
        400,
        "VALIDATION_ERROR",
        errors=["version"],
    )
    assert_error_envelope(
        patch_category(client, csrf_token, row.id, {"name": "", "version": 0}),
        400,
        "VALIDATION_ERROR",
        errors=["name"],
    )
    assert_error_envelope(
        patch_category(client, csrf_token, row.id, {"sortOrder": -5, "version": 0}),
        400,
        "VALIDATION_ERROR",
        errors=["sortOrder"],
    )
    assert_error_envelope(
        patch_category(client, csrf_token, row.id, {"courseCount": 9, "version": 0}),
        400,
        "VALIDATION_ERROR",
        errors=["courseCount"],
    )
    reload(db)
    db.refresh(row)
    assert (row.name, row.sort_order, row.version) == ("校验", 10, 0)


def test_patch_unknown_category_returns_404(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    csrf_token = admin_client(client, db, roles)

    assert_error_envelope(
        patch_category(client, csrf_token, str(uuid4()), {"sortOrder": 1, "version": 0}),
        404,
        "NOT_FOUND",
    )


def test_patch_rejects_duplicate_name_against_existing_category(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    csrf_token = admin_client(client, db, roles)
    kept = seed_category(db, name="已占用")
    target = seed_category(db, name="待改名", sort_order=20)

    assert_error_envelope(
        patch_category(client, csrf_token, target.id, {"name": "已占用", "version": 0}),
        400,
        "VALIDATION_ERROR",
        errors=["name"],
    )
    reload(db)
    db.refresh(target)
    assert target.name == "待改名"
    assert target.version == 0

    # 并发场景（提交时唯一键已被其他事务占用）由数据库 uk_categories_name 兜底；
    # 改回自身当前名称并同步调整排序不触发冲突，也不应误改其他行。
    same = assert_envelope_ok(
        patch_category(
            client, csrf_token, target.id, {"name": "待改名", "sortOrder": 21, "version": 0}
        )
    )
    assert same["sortOrder"] == 21
    assert same["version"] == 1
    reload(db)
    db.refresh(kept)
    assert kept.name == "已占用"


def test_disabling_category_keeps_course_links_and_removes_option(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    csrf_token = admin_client(client, db, roles)
    lecturer = seed_user(db, roles, username="hist-lecturer", role_codes=("lecturer",))
    category = seed_category(db, name="历史分类", sort_order=4)
    course_id = seed_course(db, lecturer_id=lecturer.id, category_id=category.id, title="旧课程")

    admin_before = list_admin_categories(client)
    assert [item["courseCount"] for item in admin_before] == [1]

    assert patch_category(
        client, csrf_token, category.id, {"enabled": False, "version": 0}
    ).status_code == 200

    # 停用后学员筛选与讲师新建选项里移除（GET /categories 对任何已登录用户口径一致）。
    assert list_categories(client) == []

    # 管理端仍展示，课程数量与课程关联保留。
    admin_after = list_admin_categories(client)
    assert admin_after[0]["enabled"] is False
    assert admin_after[0]["courseCount"] == 1

    reload(db)
    stored_category_id = db.scalar(
        text("SELECT category_id FROM courses WHERE id = :course_id"),
        {"course_id": course_id},
    )
    assert stored_category_id == category.id
    stored_name = db.scalar(
        text(
            "SELECT cc.name FROM courses c JOIN course_categories cc ON cc.id = c.category_id"
            " WHERE c.id = :course_id"
        ),
        {"course_id": course_id},
    )
    assert stored_name == "历史分类"


def test_learner_course_count_only_aggregates_published(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    csrf_token = admin_client(client, db, roles)
    lecturer = seed_user(db, roles, username="count-lecturer", role_codes=("lecturer",))
    category = seed_category(db, name="计数", sort_order=1)
    seed_course(db, lecturer_id=lecturer.id, category_id=category.id, title="草稿课程")

    admin_items = list_admin_categories(client)
    assert admin_items[0]["courseCount"] == 1
    learner_items = list_categories(client)
    assert learner_items[0]["courseCount"] == 0

    assert patch_category(
        client, csrf_token, category.id, {"sortOrder": 2, "version": 0}
    ).status_code == 200
    admin_items = list_admin_categories(client)
    assert admin_items[0]["courseCount"] == 1
    assert admin_items[0]["version"] == 1


def test_no_delete_endpoint_for_categories(
    client: TestClient,
    db: Session,
    roles: dict[str, Role],
) -> None:
    csrf_token = admin_client(client, db, roles)
    category = seed_category(db, name="不可删除")

    for path in (f"/api/v1/admin/categories/{category.id}", "/api/v1/categories"):
        response = client.delete(path, headers={"X-CSRF-Token": csrf_token})
        assert response.status_code in (404, 405), response.text

    reload(db)
    db.refresh(category)
    assert db.scalar(select(CourseCategory).where(CourseCategory.id == category.id)) is not None
