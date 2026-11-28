import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("TRUSTED_HOSTS", "testserver,localhost,127.0.0.1")
os.environ.setdefault("CORS_ALLOWED_ORIGINS", "http://localhost:5173")
os.environ.setdefault("MINIO_ACCESS_KEY", "test-access")
os.environ.setdefault("MINIO_SECRET_KEY", "test-secret")

from app.core.dependencies import check_database, check_object_storage
from app.main import create_app


@pytest.fixture
def client() -> Iterator[TestClient]:
    application = create_app()
    application.dependency_overrides[check_database] = lambda: True
    application.dependency_overrides[check_object_storage] = lambda: True
    with TestClient(application, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def unavailable_client() -> Iterator[TestClient]:
    application = create_app()
    application.dependency_overrides[check_database] = lambda: True
    application.dependency_overrides[check_object_storage] = lambda: False
    with TestClient(application, raise_server_exceptions=False) as test_client:
        yield test_client
