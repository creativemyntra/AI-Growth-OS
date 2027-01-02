"""Typed runtime settings with fail-closed development guards."""

from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import parse_qs, urlparse


LOCAL_DB_HOSTS: frozenset[str] = frozenset({"localhost", "127.0.0.1", "::1"})
LOOPBACK_BIND_HOSTS: frozenset[str] = frozenset({"localhost", "127.0.0.1", "::1"})


def is_local_database_url(database_url: str) -> bool:
    """Return True only for loopback PostgreSQL URLs or local SQLite URLs."""

    if not database_url:
        return False
    parsed = urlparse(database_url)
    scheme = parsed.scheme.split("+", 1)[0].lower()
    if scheme == "sqlite":
        return True
    if scheme in {"postgresql", "postgres"}:
        hostname = (parsed.hostname or "").lower()
        if hostname not in LOCAL_DB_HOSTS:
            return False
        query = parse_qs(parsed.query, keep_blank_values=True)
        for key in ("host", "hostaddr"):
            if key in query:
                values = query[key]
                if not values or any(v.strip().lower().strip("[]") not in LOCAL_DB_HOSTS for v in values):
                    return False
        return True
    return False


def is_loopback_host(host: str | None) -> bool:
    """Return True only when host is strictly a loopback hostname/IP."""

    if not host:
        return False
    normalized = host.strip().lower().strip("[]")
    return normalized in LOOPBACK_BIND_HOSTS


@dataclass(frozen=True)
class Settings:
    """Application settings loaded from environment variables."""

    app_env: str
    database_url: str
    bind_host: str
    enable_synthetic_identity: bool
    api_prefix: str = "/api/v1"

    @classmethod
    def from_env(cls) -> Settings:
        raw_env = os.environ.get("APP_ENV", "").strip().lower()
        database_url = os.environ.get(
            "DATABASE_URL",
            "postgresql+psycopg://postgres:postgres@localhost:5432/ai_growth_os",
        ).strip()
        bind_host = os.environ.get("APP_BIND_HOST", "127.0.0.1").strip()
        enable_synth = os.environ.get("ENABLE_SYNTHETIC_IDENTITY", "").strip().lower() in {
            "1",
            "true",
            "yes",
        }
        return cls(
            app_env=raw_env,
            database_url=database_url,
            bind_host=bind_host,
            enable_synthetic_identity=enable_synth,
        )

    def allows_synthetic_identity(
        self,
        request_host: str | None = None,
        client_host: str | None = None,
    ) -> bool:
        """Positive allowlist: development env, explicit opt-in, and loopback/Codespaces host."""

        if self.app_env != "development":
            return False
        if not self.enable_synthetic_identity:
            return False
        effective_host = request_host if request_host is not None else self.bind_host
        if is_loopback_host(effective_host):
            if client_host is not None and not is_loopback_host(client_host):
                return False
            return True
        return self._is_codespaces_dev_host(effective_host)

    @staticmethod
    def _is_codespaces_dev_host(host: str | None) -> bool:
        if not host:
            return False
        if os.environ.get("CODESPACES", "").strip().lower() != "true":
            return False
        codespace_name = os.environ.get("CODESPACE_NAME", "").strip().lower()
        normalized = host.strip().lower()
        if not normalized.endswith(".app.github.dev"):
            return False
        if not codespace_name:
            return False
        return normalized.startswith(f"{codespace_name}-")

    def allows_synthetic_seed(self) -> bool:
        """Seed script runs only when APP_ENV == 'development' and DB is local."""

        return self.app_env == "development" and is_local_database_url(self.database_url)
