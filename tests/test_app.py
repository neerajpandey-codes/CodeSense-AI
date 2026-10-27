from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def make_client() -> TestClient:
    settings = Settings(
        allowed_origins=["http://localhost:3000"],
        cors_allow_credentials=False,
    )
    return TestClient(create_app(settings))


def test_health_returns_ok() -> None:
    response = make_client().get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_errors_use_consistent_json_response() -> None:
    response = make_client().get("/missing")

    assert response.status_code == 404
    assert response.json() == {
        "error": {"code": "http_error", "message": "Not found."}
    }


def test_repository_upload_and_files_routes_are_not_implemented() -> None:
    client = make_client()

    upload_response = client.post("/repositories", json={})
    files_response = client.get("/repositories/repo-123/files")

    assert upload_response.status_code == 404
    assert upload_response.json() == {
        "error": {"code": "http_error", "message": "Not found."}
    }
    assert files_response.status_code == 404
    assert files_response.json() == {
        "error": {"code": "http_error", "message": "Not found."}
    }


def test_internal_errors_stay_sanitized_when_debug_is_enabled() -> None:
    settings = Settings(debug=True)
    application = create_app(settings)

    def fail_request() -> None:
        raise RuntimeError("private detail")

    application.add_api_route("/internal-error", fail_request)
    response = TestClient(
        application, raise_server_exceptions=False
    ).get("/internal-error")

    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "internal_error",
            "message": "Internal server error.",
        }
    }
    assert "private detail" not in response.text


def test_cors_allows_configured_origin() -> None:
    response = make_client().options(
        "/health",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 200
    assert (
        response.headers["access-control-allow-origin"]
        == "http://localhost:3000"
    )


def test_cors_rejects_unconfigured_origin() -> None:
    response = make_client().options(
        "/health",
        headers={
            "Origin": "https://untrusted.example",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers
