"""Idempotency-Key validation, request hashing, and replay helper."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import IdempotencyKey


IDEMPOTENCY_HEADER = "Idempotency-Key"
REPLAY_HEADER = "X-Idempotent-Replay"
DEFAULT_TTL_HOURS = 24


def validate_idempotency_key(raw_key: str | None) -> str | None:
    if raw_key is None:
        return None
    key = raw_key.strip()
    if not key:
        return None
    if len(key) > 128 or not all(32 < ord(ch) < 127 for ch in key):
        raise HTTPException(
            status_code=400,
            detail={
                "code": "invalid_request",
                "message": "Idempotency-Key must be 1-128 printable ASCII characters without spaces.",
            },
        )
    return key


def hash_request_payload(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def lookup_idempotent_response(
    session: Session,
    *,
    learner_id: uuid.UUID,
    endpoint_key: str,
    idempotency_key: str,
    request_hash: str,
) -> tuple[int, dict[str, object]] | None:
    """Return stored (status, body) on exact match, or raise 409 on payload mismatch."""

    record = session.scalar(
        select(IdempotencyKey).where(
            IdempotencyKey.learner_id == learner_id,
            IdempotencyKey.endpoint_key == endpoint_key,
            IdempotencyKey.idempotency_key == idempotency_key,
        )
    )
    if record is None:
        return None
    if record.request_hash != request_hash:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "idempotency_key_conflict",
                "message": "Idempotency-Key was already used with a different request payload.",
            },
        )
    return record.response_status, dict(record.response_body)


def store_idempotent_response(
    session: Session,
    *,
    learner_id: uuid.UUID,
    endpoint_key: str,
    idempotency_key: str,
    request_hash: str,
    response_status: int,
    response_body: dict[str, object],
    ttl_hours: int = DEFAULT_TTL_HOURS,
) -> None:
    now = datetime.now(timezone.utc)
    session.add(
        IdempotencyKey(
            learner_id=learner_id,
            endpoint_key=endpoint_key,
            idempotency_key=idempotency_key,
            request_hash=request_hash,
            response_status=response_status,
            response_body=response_body,
            created_at=now,
            expires_at=now + timedelta(hours=ttl_hours),
        )
    )
