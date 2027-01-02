"""Tests for Alembic migration up/down, schema constraints, and synthetic seed guards."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError

from services.api.app.config import Settings
from services.api.app.db import create_db_engine, create_session_factory
from services.api.app.models import (
    AiUsageLedger,
    Assessment,
    CurriculumTrack,
    Learner,
    LessonOrStage,
    Material,
)
from services.api.seeds.dev_synthetic import SeedSafetyError, seed_synthetic_data


API_DIR = Path(__file__).resolve().parent.parent


def _alembic_config(database_url: str) -> Config:
    cfg = Config(str(API_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", database_url)
    return cfg


def test_alembic_upgrade_downgrade_upgrade_roundtrip(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_file = tmp_path / "roundtrip.sqlite"
    db_url = f"sqlite:///{db_file}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    cfg = _alembic_config(db_url)

    command.upgrade(cfg, "head")
    engine = create_db_engine(db_url)
    tables = set(inspect(engine).get_table_names())
    expected = {
        "learners",
        "learner_sessions",
        "goals",
        "milestones",
        "curriculum_tracks",
        "curriculum_modules",
        "lessons_and_stages",
        "materials",
        "learner_stage_progress",
        "learning_sessions",
        "artifacts",
        "artifact_revisions",
        "evidence_items",
        "assessments",
        "visible_memory_items",
        "ai_chat_transcripts",
        "idempotency_keys",
        "ai_usage_ledger",
        "audit_events",
        "data_lifecycle_requests",
    }
    assert expected.issubset(tables)
    engine.dispose()

    command.downgrade(cfg, "base")
    engine = create_db_engine(db_url)
    remaining = set(inspect(engine).get_table_names()) - {"alembic_version"}
    assert remaining == set()
    engine.dispose()

    command.upgrade(cfg, "head")


def test_formative_only_assessment_rejects_score_and_rubric(tmp_path: Path) -> None:
    db_url = f"sqlite:///{tmp_path / 'constraints.sqlite'}"
    engine = create_db_engine(db_url)
    from services.api.app.db import Base

    Base.metadata.create_all(engine)
    factory = create_session_factory(engine)

    with factory() as session:
        learner = Learner(auth_subject="s1", email="s1@example.invalid", status="active")
        session.add(learner)
        session.flush()
        assert learner.transcripts_enabled is False

        session.add(
            Assessment(
                learner_id=learner.id,
                mode="formative_only",
                status="formative_feedback",
                numeric_score=Decimal("95.00"),
                observations_json={"notes": ["should fail"]},
            )
        )
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()


def test_ai_usage_ledger_deidentifies_on_learner_delete(tmp_path: Path) -> None:
    db_url = f"sqlite:///{tmp_path / 'ledger.sqlite'}"
    engine = create_db_engine(db_url)
    from services.api.app.db import Base

    Base.metadata.create_all(engine)
    factory = create_session_factory(engine)

    with factory() as session:
        learner = Learner(
            auth_subject="del-1",
            email="del1@example.invalid",
            email_verified_at=datetime.now(timezone.utc),
            status="active",
        )
        session.add(learner)
        session.flush()
        ledger = AiUsageLedger(
            learner_id=learner.id,
            correlation_id="corr-1",
            provider="synthetic",
            model="none",
            outcome="ok",
        )
        session.add(ledger)
        session.commit()
        ledger_id = ledger.id

        session.delete(learner)
        session.commit()
        session.expire_all()

        retained = session.get(AiUsageLedger, ledger_id)
        assert retained is not None
        assert retained.learner_id is None


def test_synthetic_seed_is_idempotent_and_safe_guarded(tmp_path: Path) -> None:
    db_url = f"sqlite:///{tmp_path / 'seed.sqlite'}"
    engine = create_db_engine(db_url)
    from services.api.app.db import Base

    Base.metadata.create_all(engine)
    factory = create_session_factory(engine)

    dev_settings = Settings(
        app_env="development",
        database_url=db_url,
        bind_host="127.0.0.1",
        enable_synthetic_identity=True,
    )
    with factory() as session:
        first = seed_synthetic_data(session, dev_settings)
        second = seed_synthetic_data(session, dev_settings)
        assert first == {"learners": 2, "tracks": 1, "stages": 6, "materials": 3}
        assert second == {"learners": 0, "tracks": 0, "stages": 0, "materials": 0}
        assert len(session.scalars(select(CurriculumTrack)).all()) == 1
        assert len(session.scalars(select(LessonOrStage)).all()) == 6
        assert all(m.is_synthetic for m in session.scalars(select(Material)).all())

    for bad_settings in (
        Settings(
            app_env="production",
            database_url=db_url,
            bind_host="127.0.0.1",
            enable_synthetic_identity=False,
        ),
        Settings(
            app_env="development",
            database_url="postgresql+psycopg://u:p@prod-db.example.com:5432/app",
            bind_host="127.0.0.1",
            enable_synthetic_identity=True,
        ),
        Settings(
            app_env="development",
            database_url="postgresql+psycopg://u:p@localhost:5432/app?host=/cloudsql/proj:reg:inst",
            bind_host="127.0.0.1",
            enable_synthetic_identity=True,
        ),
        Settings(
            app_env="development",
            database_url="postgresql+psycopg://u:p@localhost:5432/app?hostaddr=203.0.113.5",
            bind_host="127.0.0.1",
            enable_synthetic_identity=True,
        ),
    ):
        with factory() as session:
            with pytest.raises(SeedSafetyError):
                seed_synthetic_data(session, bad_settings)
