from fastapi.testclient import TestClient


def test_health_returns_up_without_authentication(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-request-id"]
    assert response.json()["code"] == "OK"
    assert response.json()["data"] == {
        "status": "UP",
        "database": "UP",
        "objectStorage": "UP",
    }
    assert response.json()["requestId"] == response.headers["x-request-id"]


def test_health_returns_503_with_dependency_details(unavailable_client: TestClient) -> None:
    response = unavailable_client.get("/api/v1/health")

    assert response.status_code == 503
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["code"] == "SERVICE_UNAVAILABLE"
    assert response.json()["data"] == {
        "status": "DOWN",
        "database": "UP",
        "objectStorage": "DOWN",
    }
