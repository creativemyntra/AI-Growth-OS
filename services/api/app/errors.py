"""Standard safe error envelope and X-Request-ID correlation middleware."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response


REQUEST_ID_HEADER = "X-Request-ID"


def _resolve_request_id(request: Request) -> str:
    existing = getattr(request.state, "request_id", None)
    if isinstance(existing, str) and existing:
        return existing
    raw = request.headers.get(REQUEST_ID_HEADER, "").strip()
    if raw:
        try:
            return str(uuid.UUID(raw))
        except ValueError:
            pass
    generated = str(uuid.uuid4())
    request.state.request_id = generated
    return generated


def error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    request_id: str,
    details: list[dict[str, Any]] | None = None,
) -> JSONResponse:
    """Build the canonical API v1 error envelope without stack traces or SQL."""

    return JSONResponse(
        status_code=status_code,
        headers={REQUEST_ID_HEADER: request_id},
        content={
            "error": {
                "code": code,
                "message": message,
                "request_id": request_id,
                "details": details or [],
            }
        },
    )


class RequestIDMiddleware(BaseHTTPMiddleware):
    """Attach a validated or newly generated X-Request-ID to every response."""

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        request_id = _resolve_request_id(request)
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers[REQUEST_ID_HEADER] = request_id
        return response


def _http_code_for_status(status_code: int) -> str:
    mapping = {
        400: "invalid_request",
        401: "authentication_required",
        403: "forbidden",
        404: "not_found",
        409: "conflict",
        422: "validation_error",
        429: "rate_limited",
        503: "service_unavailable",
    }
    return mapping.get(status_code, "request_error")


def register_error_handlers(app: FastAPI) -> None:
    """Register safe, non-leaking exception handlers matching API_CONTRACT_V1.md."""

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        request_id = _resolve_request_id(request)
        if isinstance(exc.detail, dict) and "code" in exc.detail and "message" in exc.detail:
            code = str(exc.detail["code"])
            message = str(exc.detail["message"])
        else:
            code = _http_code_for_status(exc.status_code)
            message = exc.detail if isinstance(exc.detail, str) else "Request failed."
        return error_response(
            status_code=exc.status_code,
            code=code,
            message=message,
            request_id=request_id,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        request_id = _resolve_request_id(request)
        tampered_fields: list[str] = []
        safe_details: list[dict[str, Any]] = []
        for err in exc.errors():
            loc = [str(part) for part in err.get("loc", ())]
            err_type = str(err.get("type", "invalid"))
            if err_type == "extra_forbidden" and loc and loc[-1] in {"learner_id", "owner_id"}:
                tampered_fields.append(loc[-1])
            safe_details.append(
                {
                    "loc": loc,
                    "type": err_type,
                    "msg": str(err.get("msg", "Invalid value")),
                }
            )

        if tampered_fields:
            factory = getattr(request.app.state, "session_factory", None)
            if factory is not None:
                from .audit import record_audit_event

                with factory() as audit_session:
                    record_audit_event(
                        audit_session,
                        actor_learner_id=getattr(request.state, "authenticated_learner_id", None),
                        actor_type="learner" if getattr(request.state, "authenticated_learner_id", None) else "system",
                        action="security.ownership_field_rejected",
                        resource_type="api",
                        resource_id=request.url.path[:128],
                        outcome="validation_error",
                        correlation_id=request_id,
                        metadata={"fields": sorted(set(tampered_fields)), "http_method": request.method},
                    )
                    audit_session.commit()

        return error_response(
            status_code=422,
            code="validation_error",
            message="Request validation failed.",
            request_id=request_id,
            details=safe_details,
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, _exc: Exception) -> JSONResponse:
        request_id = _resolve_request_id(request)
        return error_response(
            status_code=500,
            code="internal_error",
            message="An unexpected server error occurred.",
            request_id=request_id,
        )
