"""Tests for /api/v1/health, X-Request-ID, safe error envelopes, and log redaction."""

from __future__ import annotations

import json
import uuid

from fastapi.testclient import TestClient

from services.api.app.config import Settings
from services.api.app.logging_utils import format_safe_log_event
from services.api.app.main import create_app


def _dev_settings() -> Settings:
    return Settings(
        app_env="development",
        database_url="sqlite:///:memory:",
        bind_host="127.0.0.1",
        enable_synthetic_identity=True,
    )


def test_health_endpoint_returns_ok_and_request_id() -> None:
    client = TestClient(create_app(_dev_settings()))
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "ai-growth-os-api", "version": "0.1.0"}
    req_id = response.headers["X-Request-ID"]
    uuid.UUID(req_id)


def test_health_echoes_valid_client_request_id() -> None:
    client = TestClient(create_app(_dev_settings()))
    expected = str(uuid.uuid4())
    response = client.get("/api/v1/health", headers={"X-Request-ID": expected})
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == expected


def test_invalid_client_request_id_is_replaced() -> None:
    client = TestClient(create_app(_dev_settings()))
    response = client.get("/api/v1/health", headers={"X-Request-ID": "not-a-uuid\r\ninjected"})
    assert response.status_code == 200
    req_id = response.headers["X-Request-ID"]
    assert req_id != "not-a-uuid\r\ninjected"
    uuid.UUID(req_id)


def test_unknown_route_uses_safe_error_envelope() -> None:
    client = TestClient(create_app(_dev_settings()))
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "not_found"
    assert body["error"]["request_id"] == response.headers["X-Request-ID"]
    assert body["error"]["details"] == []


def test_unhandled_exception_does_not_leak_internals() -> None:
    app = create_app(_dev_settings())

    @app.get("/api/v1/boom")
    def boom() -> None:
        raise RuntimeError("SECRET_DB_PASSWORD=supersecret")

    client = TestClient(app, raise_server_exceptions=False)
    response = client.get("/api/v1/boom")
    assert response.status_code == 500
    assert "supersecret" not in response.text
    assert response.json()["error"]["code"] == "internal_error"


def test_openapi_docs_disabled_outside_development() -> None:
    for env in ("", "staging", "production"):
        settings = Settings(
            app_env=env,
            database_url="postgresql+psycopg://u:p@db.internal:5432/app",
            bind_host="0.0.0.0",
            enable_synthetic_identity=False,
        )
        client = TestClient(create_app(settings))
        assert client.get("/api/v1/docs").status_code == 404
        assert client.get("/api/v1/openapi.json").status_code == 404


def test_format_safe_log_event_drops_disallowed_fields() -> None:
    raw = format_safe_log_event(
        {
            "event": "api_request",
            "request_id": "abc",
            "status_code": 200,
            "authorization": "Bearer secret-token",
            "prompt": "private learner reflection",
        }
    )
    parsed = json.loads(raw)
    assert parsed["event"] == "api_request"
    assert "authorization" not in parsed
    assert "prompt" not in parsed
