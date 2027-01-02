"""Tests for fail-closed positive allowlist in SyntheticLocalIdentityProvider."""

from __future__ import annotations

import pytest
from starlette.requests import Request

from services.api.app.config import Settings
from services.api.app.identity import (
    IdentityConfigurationError,
    SyntheticLocalIdentityProvider,
)


def _fake_request(host: str, header_value: str | None = None) -> Request:
    headers: list[tuple[bytes, bytes]] = []
    if header_value is not None:
        headers.append((b"x-dev-learner", header_value.encode("utf-8")))
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/api/v1/me",
        "headers": headers,
        "scheme": "http",
        "server": (host, 8000),
    }
    return Request(scope)


@pytest.mark.parametrize("env", ["", "staging", "production", "prod", "test"])
def test_synthetic_provider_fails_closed_outside_development(env: str) -> None:
    settings = Settings(
        app_env=env,
        database_url="sqlite:///:memory:",
        bind_host="127.0.0.1",
        enable_synthetic_identity=True,
    )
    with pytest.raises(IdentityConfigurationError):
        SyntheticLocalIdentityProvider(settings)


def test_synthetic_provider_requires_explicit_opt_in() -> None:
    settings = Settings(
        app_env="development",
        database_url="sqlite:///:memory:",
        bind_host="127.0.0.1",
        enable_synthetic_identity=False,
    )
    with pytest.raises(IdentityConfigurationError):
        SyntheticLocalIdentityProvider(settings)


def test_synthetic_provider_rejects_non_loopback_bind_host(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CODESPACES", raising=False)
    settings = Settings(
        app_env="development",
        database_url="sqlite:///:memory:",
        bind_host="0.0.0.0",
        enable_synthetic_identity=True,
    )
    with pytest.raises(IdentityConfigurationError):
        SyntheticLocalIdentityProvider(settings)


def test_synthetic_provider_resolves_known_dev_identities_on_loopback() -> None:
    settings = Settings(
        app_env="development",
        database_url="sqlite:///:memory:",
        bind_host="127.0.0.1",
        enable_synthetic_identity=True,
    )
    provider = SyntheticLocalIdentityProvider(settings)

    learner_a = provider.resolve_identity(_fake_request("127.0.0.1", "learner-a"))
    assert learner_a is not None
    assert learner_a.email_verified is True
    assert learner_a.auth_subject == "synth-learner-a"

    unverified = provider.resolve_identity(_fake_request("localhost", "unverified"))
    assert unverified is not None
    assert unverified.email_verified is False

    assert provider.resolve_identity(_fake_request("127.0.0.1", None)) is None
    assert provider.resolve_identity(_fake_request("127.0.0.1", "unknown-user")) is None


def test_synthetic_provider_denies_remote_request_host_even_when_initialized(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("CODESPACES", raising=False)
    settings = Settings(
        app_env="development",
        database_url="sqlite:///:memory:",
        bind_host="127.0.0.1",
        enable_synthetic_identity=True,
    )
    provider = SyntheticLocalIdentityProvider(settings)
    assert provider.resolve_identity(_fake_request("evil.example.com", "learner-a")) is None


def test_synthetic_provider_allows_codespaces_host_only_when_codespaces_true(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CODESPACES", "true")
    monkeypatch.setenv("CODESPACE_NAME", "demo")
    settings = Settings(
        app_env="development",
        database_url="sqlite:///:memory:",
        bind_host="127.0.0.1",
        enable_synthetic_identity=True,
    )
    provider = SyntheticLocalIdentityProvider(settings)
    resolved = provider.resolve_identity(_fake_request("demo-8000.app.github.dev", "learner-b"))
    assert resolved is not None
    assert resolved.auth_subject == "synth-learner-b"
    assert provider.resolve_identity(_fake_request("other-8000.app.github.dev", "learner-b")) is None


def test_synthetic_provider_denies_spoofed_loopback_host_from_remote_client() -> None:
    settings = Settings(
        app_env="development",
        database_url="sqlite:///:memory:",
        bind_host="127.0.0.1",
        enable_synthetic_identity=True,
    )
    provider = SyntheticLocalIdentityProvider(settings)
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/api/v1/me",
        "headers": [(b"x-dev-learner", b"learner-a")],
        "scheme": "http",
        "server": ("127.0.0.1", 8000),
        "client": ("203.0.113.10", 54321),
    }
    assert provider.resolve_identity(Request(scope)) is None
