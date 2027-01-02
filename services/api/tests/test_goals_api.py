"""Positive, negative, and edge tests for Goals and Milestones /api/v1 slice (#46)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select

from services.api.app.config import Settings
from services.api.app.db import Base, create_db_engine, create_session_factory
from services.api.app.identity import SyntheticLocalIdentityProvider
from services.api.app.main import create_app
from services.api.app.models import AuditEvent, Goal, Learner


def _build_client(tmp_path: Path) -> tuple[TestClient, object]:
    db_url = f"sqlite:///{tmp_path / 'goals.sqlite'}"
    engine = create_db_engine(db_url)
    Base.metadata.create_all(engine)
    factory = create_session_factory(engine)
    now = datetime.now(timezone.utc)
    with factory() as session:
        session.add_all(
            [
                Learner(
                    auth_subject="synth-learner-a",
                    email="learner-a@example.invalid",
                    email_verified_at=now,
                    status="active",
                ),
                Learner(
                    auth_subject="synth-learner-b",
                    email="learner-b@example.invalid",
                    email_verified_at=now,
                    status="active",
                ),
                Learner(
                    auth_subject="synth-learner-unverified",
                    email="unverified@example.invalid",
                    email_verified_at=None,
                    status="pending_verification",
                ),
            ]
        )
        session.commit()

    settings = Settings(
        app_env="development",
        database_url=db_url,
        bind_host="127.0.0.1",
        enable_synthetic_identity=True,
    )
    provider = SyntheticLocalIdentityProvider(settings)
    app = create_app(
        settings,
        session_factory=factory,
        identity_provider=provider,
        allowed_origins=frozenset({"http://localhost:3000", "http://testserver"}),
    )
    return TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 50000)), factory


def test_anonymous_and_unverified_denied(tmp_path: Path) -> None:
    client, factory = _build_client(tmp_path)

    anon = client.get("/api/v1/goals")
    assert anon.status_code == 401
    assert anon.json()["error"]["code"] == "authentication_required"

    unverified = client.get("/api/v1/goals", headers={"X-Dev-Learner": "unverified"})
    assert unverified.status_code == 403
    assert unverified.json()["error"]["code"] == "email_verification_required"

    with factory() as session:
        events = session.scalars(
            select(AuditEvent).where(AuditEvent.action == "auth.access_denied")
        ).all()
        assert len(events) == 1


def test_goals_and_milestones_crud_and_state_transitions(tmp_path: Path) -> None:
    client, factory = _build_client(tmp_path)
    headers = {"X-Dev-Learner": "learner-a"}

    created = client.post(
        "/api/v1/goals",
        headers=headers,
        json={"title": "Ship support copilot eval plan", "outcome_statement": "Traceable rubric draft"},
    )
    assert created.status_code == 201
    goal = created.json()
    goal_id = goal["id"]
    assert goal["status"] == "active"

    listed = client.get("/api/v1/goals", headers=headers)
    assert listed.status_code == 200
    assert [g["id"] for g in listed.json()["items"]] == [goal_id]

    updated = client.patch(
        f"/api/v1/goals/{goal_id}",
        headers=headers,
        json={"status": "paused"},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "paused"

    bad_transition = client.patch(
        f"/api/v1/goals/{goal_id}",
        headers=headers,
        json={"status": "completed"},
    )
    assert bad_transition.status_code == 409
    assert bad_transition.json()["error"]["code"] == "invalid_state_transition"

    ms = client.post(
        f"/api/v1/goals/{goal_id}/milestones",
        headers=headers,
        json={"title": "Draft guardrail table"},
    )
    assert ms.status_code == 201
    ms_id = ms.json()["id"]
    assert ms.json()["status"] == "planned"

    ms_done = client.patch(
        f"/api/v1/milestones/{ms_id}",
        headers=headers,
        json={"status": "completed"},
    )
    assert ms_done.status_code == 200
    assert ms_done.json()["completed_at"] is not None

    ms_invalid = client.patch(
        f"/api/v1/milestones/{ms_id}",
        headers=headers,
        json={"status": "planned"},
    )
    assert ms_invalid.status_code == 409

    with factory() as session:
        actions = {e.action for e in session.scalars(select(AuditEvent)).all()}
        assert "goal.created" in actions
        assert "goal.status_changed" in actions
        assert "milestone.created" in actions
        assert "milestone.status_changed" in actions


def test_cross_account_isolation_masks_foreign_ids_as_404(tmp_path: Path) -> None:
    client, factory = _build_client(tmp_path)
    a_headers = {"X-Dev-Learner": "learner-a"}
    b_headers = {"X-Dev-Learner": "learner-b"}

    goal_resp = client.post("/api/v1/goals", headers=a_headers, json={"title": "Private goal A"})
    goal_id = goal_resp.json()["id"]
    ms_resp = client.post(f"/api/v1/goals/{goal_id}/milestones", headers=a_headers, json={"title": "MS A"})
    ms_id = ms_resp.json()["id"]

    assert client.get("/api/v1/goals", headers=b_headers).json()["items"] == []
    assert client.get(f"/api/v1/goals/{goal_id}", headers=b_headers).status_code == 404
    assert client.patch(f"/api/v1/goals/{goal_id}", headers=b_headers, json={"title": "Hijacked"}).status_code == 404
    assert client.get(f"/api/v1/goals/{goal_id}/milestones", headers=b_headers).status_code == 404
    assert client.patch(f"/api/v1/milestones/{ms_id}", headers=b_headers, json={"title": "Hijacked"}).status_code == 404
    assert client.get(f"/api/v1/goals/{uuid.uuid4()}", headers=b_headers).status_code == 404

    with factory() as session:
        denied = session.scalars(
            select(AuditEvent).where(AuditEvent.action.in_(["goal.cross_account_denied", "milestone.cross_account_denied"]))
        ).all()
        assert len(denied) == 4


def test_client_supplied_learner_id_rejected_422_and_audited(tmp_path: Path) -> None:
    client, factory = _build_client(tmp_path)
    tampered_id = str(uuid.uuid4())
    resp = client.post(
        "/api/v1/goals",
        headers={"X-Dev-Learner": "learner-a"},
        json={"title": "Tampered", "learner_id": tampered_id},
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "validation_error"
    assert "input" not in resp.json()["error"]["details"][0]
    assert tampered_id not in resp.text

    with factory() as session:
        events = session.scalars(
            select(AuditEvent).where(AuditEvent.action == "security.ownership_field_rejected")
        ).all()
        assert len(events) == 1
        assert events[0].metadata_redacted["fields"] == ["learner_id"]


def test_idempotency_replay_and_conflict(tmp_path: Path) -> None:
    client, factory = _build_client(tmp_path)
    headers = {"X-Dev-Learner": "learner-a", "Idempotency-Key": "goal-retry-1"}

    first = client.post("/api/v1/goals", headers=headers, json={"title": "One goal"})
    assert first.status_code == 201
    assert "X-Idempotent-Replay" not in first.headers

    replay = client.post("/api/v1/goals", headers=headers, json={"title": "One goal"})
    assert replay.status_code == 201
    assert replay.headers.get("X-Idempotent-Replay") == "true"
    assert replay.json()["id"] == first.json()["id"]

    conflict = client.post("/api/v1/goals", headers=headers, json={"title": "Different goal"})
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "idempotency_key_conflict"

    with factory() as session:
        assert len(session.scalars(select(Goal)).all()) == 1


def test_csrf_and_origin_validation_on_mutations(tmp_path: Path) -> None:
    client, _factory = _build_client(tmp_path)
    headers = {"X-Dev-Learner": "learner-a"}

    cross_origin = client.post(
        "/api/v1/goals",
        headers={**headers, "Origin": "https://evil.example.com"},
        json={"title": "CSRF attempt"},
    )
    assert cross_origin.status_code == 403

    client.cookies.set("session", "dummy-cookie-session")
    client.cookies.set("csrf_token", "expected-token")

    missing_origin = client.post("/api/v1/goals", headers=headers, json={"title": "No origin"})
    assert missing_origin.status_code == 403

    bad_csrf = client.post(
        "/api/v1/goals",
        headers={**headers, "Origin": "http://localhost:3000", "X-CSRF-Token": "wrong"},
        json={"title": "Bad CSRF"},
    )
    assert bad_csrf.status_code == 403

    valid_csrf = client.post(
        "/api/v1/goals",
        headers={**headers, "Origin": "http://localhost:3000", "X-CSRF-Token": "expected-token"},
        json={"title": "Valid cookie mutation"},
    )
    assert valid_csrf.status_code == 201

    import pytest
    from fastapi import HTTPException
    from starlette.requests import Request
    from services.api.app.deps import verify_csrf_and_origin

    non_ascii_req = Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/v1/goals",
            "scheme": "http",
            "server": ("127.0.0.1", 8000),
            "app": client.app,
            "headers": [
                (b"origin", b"http://localhost:3000"),
                (b"cookie", b"session=dummy; csrf_token=expected-token"),
                (b"x-csrf-token", "bad-\u00e9".encode("latin-1")),
            ],
        }
    )
    with pytest.raises(HTTPException) as exc_info:
        verify_csrf_and_origin(non_ascii_req)
    assert exc_info.value.status_code == 403


def test_patch_explicit_null_non_nullable_fields_returns_422(tmp_path: Path) -> None:
    client, _factory = _build_client(tmp_path)
    headers = {"X-Dev-Learner": "learner-a"}

    goal_id = client.post("/api/v1/goals", headers=headers, json={"title": "Valid goal"}).json()["id"]
    ms_id = client.post(f"/api/v1/goals/{goal_id}/milestones", headers=headers, json={"title": "Valid ms"}).json()["id"]

    assert client.patch(f"/api/v1/goals/{goal_id}", headers=headers, json={"title": None}).status_code == 422
    assert client.patch(f"/api/v1/goals/{goal_id}", headers=headers, json={"outcome_statement": None}).status_code == 422
    assert client.patch(f"/api/v1/milestones/{ms_id}", headers=headers, json={"title": None}).status_code == 422

    # Nullable fields remain clearable
    assert client.patch(f"/api/v1/goals/{goal_id}", headers=headers, json={"target_date": None}).status_code == 200
    assert client.patch(f"/api/v1/milestones/{ms_id}", headers=headers, json={"due_date": None}).status_code == 200
