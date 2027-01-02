"""FastAPI dependencies for DB sessions, authentication, verification, and CSRF/Origin."""

from __future__ import annotations

import hmac
import os
from collections.abc import Generator
from urllib.parse import urlparse

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from .audit import record_audit_event
from .errors import _resolve_request_id
from .identity import AuthenticatedIdentity, IdentityProvider
from .models import Learner


CSRF_COOKIE_NAME = "csrf_token"
CSRF_HEADER_NAME = "X-CSRF-Token"
SESSION_COOKIE_NAME = "session"
SAFE_METHODS: frozenset[str] = frozenset({"GET", "HEAD", "OPTIONS"})


def get_db_session(request: Request) -> Generator[Session, None, None]:
    factory: sessionmaker[Session] | None = getattr(request.app.state, "session_factory", None)
    if factory is None:
        raise HTTPException(
            status_code=503,
            detail={"code": "service_unavailable", "message": "Database session factory is not configured."},
        )
    session = factory()
    try:
        yield session
    finally:
        session.close()


def get_identity_provider(request: Request) -> IdentityProvider | None:
    return getattr(request.app.state, "identity_provider", None)


def _allowed_origins(request: Request) -> set[str]:
    configured = getattr(request.app.state, "allowed_origins", None)
    if isinstance(configured, (set, frozenset, list, tuple)):
        return {o.rstrip("/").lower() for o in configured if isinstance(o, str) and o.strip()}
    raw = os.environ.get("ALLOWED_ORIGINS", "")
    origins = {part.strip().rstrip("/").lower() for part in raw.split(",") if part.strip()}
    if origins:
        return origins
    settings = getattr(request.app.state, "settings", None)
    if settings is not None and getattr(settings, "app_env", "") == "development":
        return {
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:8000",
            "http://127.0.0.1:8000",
        }
    return set()


def _is_origin_allowed(origin: str, request: Request) -> bool:
    normalized = origin.strip().rstrip("/").lower()
    if normalized in _allowed_origins(request):
        return True
    settings = getattr(request.app.state, "settings", None)
    if settings is not None and getattr(settings, "app_env", "") == "development":
        parsed = urlparse(normalized)
        if (
            parsed.scheme == request.url.scheme.lower()
            and parsed.netloc == request.url.netloc.lower()
        ):
            return True
    return False


def verify_csrf_and_origin(request: Request) -> None:
    """Enforce Origin allowlist and double-submit CSRF token for cookie-authenticated mutations."""

    if request.method.upper() in SAFE_METHODS:
        return

    origin = request.headers.get("Origin")
    if origin is not None and not _is_origin_allowed(origin, request):
        raise HTTPException(
            status_code=403,
            detail={"code": "forbidden", "message": "Cross-origin request rejected."},
        )

    if SESSION_COOKIE_NAME in request.cookies:
        if origin is None:
            raise HTTPException(
                status_code=403,
                detail={"code": "forbidden", "message": "Origin header required for cookie-authenticated writes."},
            )
        cookie_token = request.cookies.get(CSRF_COOKIE_NAME, "")
        header_token = request.headers.get(CSRF_HEADER_NAME, "")
        if (
            not cookie_token
            or not header_token
            or not hmac.compare_digest(cookie_token.encode("utf-8"), header_token.encode("utf-8"))
        ):
            raise HTTPException(
                status_code=403,
                detail={"code": "forbidden", "message": "Invalid or missing CSRF token."},
            )


def require_verified_learner(
    request: Request,
    session: Session = Depends(get_db_session),
    provider: IdentityProvider | None = Depends(get_identity_provider),
) -> Learner:
    """Resolve authenticated identity, enforce email verification, and return DB Learner."""

    verify_csrf_and_origin(request)
    request_id = _resolve_request_id(request)

    if provider is None:
        raise HTTPException(
            status_code=401,
            detail={"code": "authentication_required", "message": "Authentication required."},
        )

    identity: AuthenticatedIdentity | None = provider.resolve_identity(request)
    if identity is None:
        raise HTTPException(
            status_code=401,
            detail={"code": "authentication_required", "message": "Authentication required."},
        )

    if not identity.email_verified:
        record_audit_event(
            session,
            actor_learner_id=None,
            actor_type="system",
            action="auth.access_denied",
            resource_type="api",
            resource_id=request.url.path[:128],
            outcome="email_verification_required",
            correlation_id=request_id,
            metadata={"reason": "unverified_email", "http_method": request.method},
        )
        session.commit()
        raise HTTPException(
            status_code=403,
            detail={
                "code": "email_verification_required",
                "message": "Email verification is required before accessing private records.",
            },
        )

    learner = session.scalar(
        select(Learner).where(Learner.auth_subject == identity.auth_subject)
    )
    if learner is None or learner.email_verified_at is None or learner.status != "active":
        raise HTTPException(
            status_code=403,
            detail={
                "code": "email_verification_required",
                "message": "Verified active learner account is required.",
            },
        )

    request.state.authenticated_learner_id = learner.id
    return learner
