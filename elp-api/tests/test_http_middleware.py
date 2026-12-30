from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_cors_preflight_allows_cover_conditional_request_header() -> None:
    settings = Settings(
        _env_file=None,
        cors_allowed_origins=["https://web.example.test"],
        trusted_hosts=["testserver"],
    )
    with TestClient(create_app(settings), base_url="https://testserver") as client:
        response = client.options(
            "/api/v1/files/course-covers/cov_example",
            headers={
                "Origin": "https://web.example.test",
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "If-None-Match",
            },
        )

    assert response.status_code == 200
    allowed = response.headers["access-control-allow-headers"].lower()
    assert "if-none-match" in allowed


def test_request_id_middleware_propagates_valid_upstream_header() -> None:
    settings = Settings(_env_file=None, trusted_hosts=["testserver"])
    with TestClient(create_app(settings), base_url="https://testserver") as client:
        response = client.get(
            "/api/v1/auth/csrf",
            headers={"X-Request-ID": "nginx_req_1234567890abcdef"},
        )

    assert response.status_code == 200
    assert response.headers["x-request-id"] == "nginx_req_1234567890abcdef"
    assert response.json()["requestId"] == "nginx_req_1234567890abcdef"


def test_request_id_middleware_rejects_unsafe_upstream_header() -> None:
    settings = Settings(_env_file=None, trusted_hosts=["testserver"])
    with TestClient(create_app(settings), base_url="https://testserver") as client:
        response = client.get(
            "/api/v1/auth/csrf",
            headers={"X-Request-ID": "bad id; log-injection"},
        )

    assert response.status_code == 200
    returned = response.headers["x-request-id"]
    assert returned != "bad id; log-injection"
    assert len(returned) == 32
    assert response.json()["requestId"] == returned
