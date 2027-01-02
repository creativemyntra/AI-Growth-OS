"""Redacted structured logging helpers that never emit tokens or prompts."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any


ALLOWED_EVENT_FIELDS: frozenset[str] = frozenset(
    {
        "event",
        "request_id",
        "method",
        "path",
        "status_code",
        "latency_ms",
        "actor_learner_id",
        "action",
        "resource_type",
        "resource_id",
        "outcome",
    }
)


def format_safe_log_event(fields: dict[str, Any]) -> str:
    """Serialize only allowlisted event fields to JSON."""

    payload: dict[str, Any] = {
        "ts": datetime.now(timezone.utc).isoformat(),
    }
    for key, value in fields.items():
        if key in ALLOWED_EVENT_FIELDS:
            payload[key] = value
    return json.dumps(payload, sort_keys=True, default=str)


def get_logger(name: str = "ai_growth_os.api") -> logging.Logger:
    return logging.getLogger(name)
