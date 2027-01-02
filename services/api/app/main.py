"""FastAPI application factory for AI Growth OS (Phase 0 / Track C skeleton)."""

from __future__ import annotations

from fastapi import FastAPI

from .config import Settings
from .errors import RequestIDMiddleware, register_error_handlers


def create_app(settings: Settings | None = None) -> FastAPI:
    active_settings = settings or Settings.from_env()
    app = FastAPI(
        title="AI Growth OS API",
        version="0.1.0",
        docs_url="/api/v1/docs" if active_settings.app_env == "development" else None,
        redoc_url=None,
        openapi_url="/api/v1/openapi.json" if active_settings.app_env == "development" else None,
    )
    app.state.settings = active_settings
    app.add_middleware(RequestIDMiddleware)
    register_error_handlers(app)

    @app.get(f"{active_settings.api_prefix}/health", tags=["health"])
    def health() -> dict[str, str]:
        """Public liveness check — returns no secrets, DB details, or stack info."""
        return {"status": "ok", "service": "ai-growth-os-api", "version": "0.1.0"}

    return app


app = create_app()
