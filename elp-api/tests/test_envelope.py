from fastapi.testclient import TestClient

from app.main import create_app


def test_not_found_uses_unified_error_envelope(client: TestClient) -> None:
    response = client.get("/api/v1/missing")

    assert response.status_code == 404
    assert response.json()["code"] == "NOT_FOUND"
    assert response.json()["data"] is None
    assert response.json()["requestId"] == response.headers["x-request-id"]


def test_validation_error_uses_http_400() -> None:
    application = create_app()

    @application.get("/validate")
    def validate(limit: int) -> dict[str, int]:
        return {"limit": limit}

    with TestClient(application, raise_server_exceptions=False) as test_client:
        response = test_client.get("/validate?limit=not-an-integer")

    assert response.status_code == 400
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert response.json()["errors"][0]["field"] == "query.limit"
    assert response.json()["requestId"] == response.headers["x-request-id"]
