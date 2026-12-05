"""P0-20A 独立 MariaDB/MinIO 集成夹具；默认跳过，P0_INTEGRATION=1 时启用。"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import boto3
import httpx
import pytest
from botocore.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.db.session import get_db
from app.db.sql_baseline import execute_baseline
from app.main import create_app
from app.services.auth import login_rate_limiter

DATABASE_NAME = "elp_demo_test_p0"
BUCKET = "elp-p0-media"
INITIAL_PASSWORD = "IntegrationPass123"
FINAL_PASSWORD = "IntegrationPass456"
REPO_ROOT = Path(__file__).resolve().parents[3]


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    if os.getenv("P0_INTEGRATION") != "1":
        marker = pytest.mark.skip(
            reason="set P0_INTEGRATION=1 with the isolated integration services"
        )
        for item in items:
            if "integration" in item.path.parts:
                item.add_marker(marker)


@pytest.fixture(scope="session")
def integration_database_url() -> str:
    value = os.getenv("P0_INTEGRATION_DATABASE_URL", "mariadb+pymysql://root@127.0.0.1:13307/")
    parsed = make_url(value)
    if parsed.drivername != "mariadb+pymysql" or parsed.host not in {"127.0.0.1", "localhost"}:
        raise RuntimeError("integration database must be the isolated local MariaDB")
    return value


@pytest.fixture(scope="session")
def engine(integration_database_url: str) -> Iterator[Engine]:
    server = create_engine(integration_database_url, pool_pre_ping=True)
    with server.begin() as connection:
        connection.exec_driver_sql(f"DROP DATABASE IF EXISTS `{DATABASE_NAME}`")
        connection.exec_driver_sql(
            f"CREATE DATABASE `{DATABASE_NAME}` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci"
        )
    url = make_url(integration_database_url).set(database=DATABASE_NAME)
    test_engine = create_engine(url, pool_pre_ping=True)
    with test_engine.begin() as connection:
        execute_baseline(connection)
    env = dict(os.environ)
    env.update(
        ELP_DEMO_DB_HOST=str(url.host),
        ELP_DEMO_DB_PORT=str(url.port),
        ELP_DEMO_DB_USER=str(url.username),
        ELP_DEMO_DB_PASSWORD=str(url.password or ""),
        ELP_DEMO_DB_NAME=DATABASE_NAME,
        ELP_DEMO_INITIAL_PASSWORD=INITIAL_PASSWORD,
    )
    result = subprocess.run(
        ["uv", "run", "python", str(REPO_ROOT / "preparation/database/demo/seed_demo.py")],
        cwd=REPO_ROOT / "elp-api",
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError("integration demo seed failed")
    try:
        yield test_engine
    finally:
        test_engine.dispose()
        server.dispose()


@pytest.fixture(scope="session")
def integration_minio_endpoint() -> str:
    value = os.getenv("P0_INTEGRATION_MINIO_ENDPOINT", "http://127.0.0.1:19000")
    if not value.startswith(("http://127.0.0.1:", "http://localhost:")):
        raise RuntimeError("integration MinIO must be the isolated local service")
    return value


@pytest.fixture(scope="session")
def s3(integration_minio_endpoint: str):
    client = boto3.client(
        "s3",
        endpoint_url=integration_minio_endpoint,
        aws_access_key_id="integration-access",
        aws_secret_access_key="integration-secret",
        region_name="us-east-1",
        config=Config(
            signature_version="s3v4",
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
        ),
    )
    try:
        client.head_bucket(Bucket=BUCKET)
    except Exception:
        client.create_bucket(Bucket=BUCKET)
    paginator = client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=BUCKET):
        objects = [{"Key": item["Key"]} for item in page.get("Contents", [])]
        if objects:
            client.delete_objects(Bucket=BUCKET, Delete={"Objects": objects})
    yield client


@pytest.fixture(scope="session")
def settings(
    integration_database_url: str,
    integration_minio_endpoint: str,
    tmp_path_factory: pytest.TempPathFactory,
) -> Settings:
    return Settings(
        app_env="test",
        database_url=make_url(integration_database_url)
        .set(database=DATABASE_NAME)
        .render_as_string(hide_password=False),
        minio_public_endpoint=integration_minio_endpoint,
        minio_internal_endpoint=integration_minio_endpoint,
        minio_access_key="integration-access",
        minio_secret_key="integration-secret",
        minio_bucket=BUCKET,
        session_cookie_secure=True,
        trusted_hosts=["testserver", "localhost", "127.0.0.1"],
        cors_allowed_origins=["http://localhost:5173"],
        worker_temp_dir=str(tmp_path_factory.mktemp("p0-worker")),
    )


@pytest.fixture(scope="session")
def application(engine: Engine, settings: Settings) -> Iterator[FastAPI]:
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    app = create_app(settings)

    def override_get_db() -> Iterator[Session]:
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    yield app


class IntegrationActor:
    def __init__(self, client: TestClient, username: str) -> None:
        self.client = client
        self.username = username
        self.csrf = ""
        self.user_id = ""

    def headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers = {"X-CSRF-Token": self.csrf}
        if extra:
            headers.update(extra)
        return headers


def login_actor(app: FastAPI, username: str) -> IntegrationActor:
    login_rate_limiter.clear()
    client = TestClient(app, base_url="https://testserver")
    client.__enter__()

    def login_with(password: str) -> httpx.Response:
        # 预登录 Token 一次性消费：上一次尝试无论成败都已用掉令牌，重试必须重新取得。
        pre = client.get("/api/v1/auth/csrf")
        assert pre.status_code == 200
        pre_csrf = pre.json()["data"]["csrfToken"]
        return client.post(
            "/api/v1/auth/login",
            json={"username": username, "password": password},
            headers={"X-CSRF-Token": pre_csrf},
        )

    response = login_with(FINAL_PASSWORD)
    if response.status_code == 401:
        response = login_with(INITIAL_PASSWORD)
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    actor = IntegrationActor(client, username)
    actor.csrf = str(data["csrfToken"])
    actor.user_id = str(data["user"]["id"])
    if data["user"]["mustChangePassword"]:
        changed = client.post(
            "/api/v1/users/me/password",
            json={"currentPassword": INITIAL_PASSWORD, "newPassword": FINAL_PASSWORD},
            headers=actor.headers(),
        )
        assert changed.status_code == 200, changed.text
        actor.csrf = str(changed.json()["data"]["csrfToken"])
    return actor


@pytest.fixture
def actor_factory(application: FastAPI):
    @contextmanager
    def factory() -> Iterator[Any]:
        actors: list[IntegrationActor] = []
        try:
            yield lambda username: actors.append(login_actor(application, username)) or actors[-1]
        finally:
            for actor in actors:
                actor.client.__exit__(None, None, None)
            login_rate_limiter.clear()

    return factory


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    with Session(engine) as session:
        yield session


@pytest.fixture
def database_counts(db: Session) -> dict[str, int]:
    tables = (
        "users",
        "courses",
        "videos",
        "learning_sessions",
        "video_progress",
        "progress_events",
        "course_ratings",
        "course_comments",
        "course_comment_moderation_records",
        "course_audit_records",
    )
    return {
        table: int(db.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one())
        for table in tables
    }
