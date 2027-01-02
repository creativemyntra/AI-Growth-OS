"""FastAPI application factory for AI Growth OS (Phase 0 / Track C skeleton)."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from sqlalchemy.orm import Session, sessionmaker

from .config import Settings
from .errors import RequestIDMiddleware, register_error_handlers
from .identity import IdentityProvider
from .routers.goals import router as goals_router


def create_app(
    settings: Settings | None = None,
    *,
    session_factory: sessionmaker[Session] | None = None,
    identity_provider: IdentityProvider | None = None,
    allowed_origins: frozenset[str] | set[str] | None = None,
) -> FastAPI:
    active_settings = settings or Settings.from_env()
    app = FastAPI(
        title="AI Growth OS API",
        version="0.1.0",
        docs_url="/api/v1/docs" if active_settings.app_env == "development" else None,
        redoc_url=None,
        openapi_url="/api/v1/openapi.json" if active_settings.app_env == "development" else None,
    )
    app.state.settings = active_settings
    app.state.session_factory = session_factory
    app.state.identity_provider = identity_provider
    if allowed_origins is not None:
        app.state.allowed_origins = allowed_origins
    app.add_middleware(RequestIDMiddleware)
    register_error_handlers(app)

    @app.get(f"{active_settings.api_prefix}/health", tags=["health"])
    def health() -> dict[str, Any]:
        """Public liveness check — returns no secrets, DB details, or stack info."""
        return {"status": "ok", "service": "ai-growth-os-api", "version": "0.1.0"}

    app.include_router(goals_router, prefix=active_settings.api_prefix)
    return app


app = create_app()
