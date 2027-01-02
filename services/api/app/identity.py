"""IdentityProvider protocol and fail-closed SyntheticLocalIdentityProvider."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from fastapi import Request

from .config import Settings


class IdentityConfigurationError(RuntimeError):
    """Raised when an insecure identity provider is configured outside allowed dev environments."""


@dataclass(frozen=True)
class AuthenticatedIdentity:
    auth_subject: str
    email: str
    email_verified: bool


class IdentityProvider(Protocol):
    """Adapter interface isolating authentication from domain services."""

    def resolve_identity(self, request: Request) -> AuthenticatedIdentity | None:
        """Return verified identity for the incoming request, or None if unauthenticated."""


SYNTHETIC_DEV_IDENTITIES: dict[str, AuthenticatedIdentity] = {
    "learner-a": AuthenticatedIdentity(
        auth_subject="synth-learner-a",
        email="learner-a@example.invalid",
        email_verified=True,
    ),
    "learner-b": AuthenticatedIdentity(
        auth_subject="synth-learner-b",
        email="learner-b@example.invalid",
        email_verified=True,
    ),
    "unverified": AuthenticatedIdentity(
        auth_subject="synth-learner-unverified",
        email="unverified@example.invalid",
        email_verified=False,
    ),
}


class SyntheticLocalIdentityProvider:
    """Loopback/Codespaces-only development identity provider (strict positive allowlist).

    Never usable when APP_ENV is unset, 'staging', 'production', or without explicit
    ENABLE_SYNTHETIC_IDENTITY=true on a loopback/Codespaces dev host.
    """

    HEADER_NAME = "X-Dev-Learner"

    def __init__(self, settings: Settings) -> None:
        if not settings.allows_synthetic_identity():
            raise IdentityConfigurationError(
                "SyntheticLocalIdentityProvider refused to initialize: requires "
                "APP_ENV=development, ENABLE_SYNTHETIC_IDENTITY=true, and a loopback or "
                "Codespaces development host."
            )
        self._settings = settings

    def resolve_identity(self, request: Request) -> AuthenticatedIdentity | None:
        host = request.url.hostname
        client_host = request.client.host if request.client is not None else None
        if not self._settings.allows_synthetic_identity(
            request_host=host,
            client_host=client_host,
        ):
            return None
        key = request.headers.get(self.HEADER_NAME, "").strip().lower()
        return SYNTHETIC_DEV_IDENTITIES.get(key)
