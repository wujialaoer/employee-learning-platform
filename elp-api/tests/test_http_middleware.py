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
