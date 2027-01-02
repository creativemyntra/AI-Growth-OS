"""Localhost-only synthetic seed script for Codespaces/local development."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..app.config import Settings
from ..app.db import create_db_engine, create_session_factory
from ..app.models import (
    CurriculumModule,
    CurriculumTrack,
    Learner,
    LessonOrStage,
    Material,
)


class SeedSafetyError(RuntimeError):
    """Raised when synthetic seeding is attempted outside local development."""


def assert_safe_to_seed(settings: Settings) -> None:
    if not settings.allows_synthetic_seed():
        raise SeedSafetyError(
            "Refusing to run synthetic seed: requires APP_ENV=development and a "
            "localhost/local database URL."
        )


SUPPORT_COPILOT_STAGES: tuple[tuple[int, str, str], ...] = (
    (1, "Opportunity Selection", "Draft a short opportunity framing note for the support copilot."),
    (2, "Workflow & Human Review Design", "Map where the support agent edits, accepts, or rejects drafts."),
    (3, "Risk & Guardrails", "List hallucination, privacy, and escalation guardrails."),
    (4, "Evaluation Plan", "Define formative review criteria balancing speed and correctness."),
    (5, "Launch Readiness", "Write a phased rollout and rollback checklist."),
    (6, "Post-Launch Monitoring", "Specify operational alerts and review cadence."),
)


def seed_synthetic_data(session: Session, settings: Settings) -> dict[str, int]:
    """Idempotently seed 2 synthetic learners + fictional support-copilot starter pack."""

    assert_safe_to_seed(settings)
    now = datetime.now(timezone.utc)
    created = {"learners": 0, "tracks": 0, "stages": 0, "materials": 0}

    for subject, email in (
        ("synth-learner-a", "learner-a@example.invalid"),
        ("synth-learner-b", "learner-b@example.invalid"),
    ):
        existing = session.scalar(select(Learner).where(Learner.auth_subject == subject))
        if existing is None:
            session.add(
                Learner(
                    auth_subject=subject,
                    email=email,
                    email_verified_at=now,
                    status="active",
                    transcripts_enabled=False,
                )
            )
            created["learners"] += 1

    track = session.scalar(
        select(CurriculumTrack).where(
            CurriculumTrack.slug == "ai-support-copilot",
            CurriculumTrack.version == "0.1-synthetic",
        )
    )
    if track is None:
        track = CurriculumTrack(
            slug="ai-support-copilot",
            version="0.1-synthetic",
            title="Customer-Support Copilot (Synthetic Starter Pack)",
            audience="PMs and programme managers building AI products",
            status="active",
        )
        session.add(track)
        session.flush()
        created["tracks"] += 1

        module = CurriculumModule(
            track_id=track.id,
            ordinal=1,
            title="End-to-End AI Feature Lifecycle",
            description="Fictional 6-stage learning simulation (PD-002, PD-003, PD-009).",
        )
        session.add(module)
        session.flush()

        for ordinal, title, prompt in SUPPORT_COPILOT_STAGES:
            session.add(
                LessonOrStage(
                    module_id=module.id,
                    ordinal=ordinal,
                    kind="case_stage",
                    title=title,
                    prerequisites=[],
                    expected_artifact_prompt=prompt,
                )
            )
            created["stages"] += 1

    synthetic_materials = (
        ("Help Center: Refund Policy (Synthetic)", "https://example.invalid/refund-policy", "accessible", "verified"),
        ("Escalation Runbook (Synthetic - Stale)", "https://example.invalid/escalation-v0", "accessible", "stale"),
        ("Legacy Macro Guide (Synthetic - Unavailable)", "https://example.invalid/legacy-macros", "unavailable", "unreviewed"),
    )
    for title, url, access_status, verification_status in synthetic_materials:
        existing_mat = session.scalar(select(Material).where(Material.source_url_or_ref == url))
        if existing_mat is None:
            session.add(
                Material(
                    learner_id=None,
                    title=title,
                    publisher_or_owner="Synthetic Starter Pack",
                    source_url_or_ref=url,
                    version_or_date="2027-01-02",
                    access_status=access_status,
                    verification_status=verification_status,
                    is_synthetic=True,
                )
            )
            created["materials"] += 1

    session.commit()
    return created


def main() -> None:
    settings = Settings.from_env()
    assert_safe_to_seed(settings)
    engine = create_db_engine(settings.database_url)
    factory = create_session_factory(engine)
    with factory() as session:
        summary = seed_synthetic_data(session, settings)
    print(f"Synthetic seed complete: {summary}")


if __name__ == "__main__":
    main()
