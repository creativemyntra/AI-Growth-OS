"""Audit event helper — stores strictly redacted metadata without tokens or prompts."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from .models import AuditEvent


ALLOWED_AUDIT_METADATA_KEYS: frozenset[str] = frozenset(
    {
        "field",
        "fields",
        "from_status",
        "to_status",
        "reason",
        "idempotent_replay",
        "http_method",
    }
)


def redact_audit_metadata(metadata: dict[str, Any] | None) -> dict[str, object]:
    if not metadata:
        return {}
    return {
        key: value
        for key, value in metadata.items()
        if key in ALLOWED_AUDIT_METADATA_KEYS
    }


def record_audit_event(
    session: Session,
    *,
    actor_learner_id: uuid.UUID | None,
    action: str,
    resource_type: str,
    resource_id: str,
    outcome: str,
    correlation_id: str,
    actor_type: str = "learner",
    metadata: dict[str, Any] | None = None,
) -> AuditEvent:
    """Append a redacted AuditEvent row to the current DB session."""

    event = AuditEvent(
        actor_learner_id=actor_learner_id,
        actor_type=actor_type,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        outcome=outcome,
        correlation_id=correlation_id,
        metadata_redacted=redact_audit_metadata(metadata),
    )
    session.add(event)
    return event
