"""Canonical Phase 0 relational domain models (DOMAIN_MODEL_AND_MIGRATIONS.md)."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Learner(Base):
    __tablename__ = "learners"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'pending_verification', 'deletion_requested', 'deleted')",
            name="ck_learners_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    auth_subject: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending_verification")
    transcripts_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)


class LearnerSession(Base):
    __tablename__ = "learner_sessions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    learner_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("learners.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class Goal(Base):
    __tablename__ = "goals"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'paused', 'completed', 'archived')",
            name="ck_goals_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    learner_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("learners.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    outcome_statement: Mapped[str] = mapped_column(Text, nullable=False, default="")
    target_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)


class Milestone(Base):
    __tablename__ = "milestones"
    __table_args__ = (
        CheckConstraint(
            "status IN ('planned', 'in_progress', 'completed', 'blocked')",
            name="ck_milestones_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    learner_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("learners.id", ondelete="CASCADE"), nullable=False, index=True)
    goal_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("goals.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="planned")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CurriculumTrack(Base):
    __tablename__ = "curriculum_tracks"
    __table_args__ = (
        UniqueConstraint("slug", "version", name="uq_curriculum_tracks_slug_version"),
        CheckConstraint("status IN ('draft', 'active', 'archived')", name="ck_tracks_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(120), nullable=False)
    version: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    audience: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")


class CurriculumModule(Base):
    __tablename__ = "curriculum_modules"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    track_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("curriculum_tracks.id", ondelete="CASCADE"), nullable=False, index=True)
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")


class LessonOrStage(Base):
    __tablename__ = "lessons_and_stages"
    __table_args__ = (
        CheckConstraint("kind IN ('lesson', 'case_stage')", name="ck_lessons_kind"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    module_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("curriculum_modules.id", ondelete="CASCADE"), nullable=False, index=True)
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False, default="case_stage")
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    prerequisites: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    expected_artifact_prompt: Mapped[str] = mapped_column(Text, nullable=False, default="")


class Material(Base):
    __tablename__ = "materials"
    __table_args__ = (
        CheckConstraint("access_status IN ('accessible', 'unavailable', 'restricted')", name="ck_materials_access"),
        CheckConstraint(
            "verification_status IN ('unreviewed', 'verified', 'stale', 'rejected')",
            name="ck_materials_verification",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    learner_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("learners.id", ondelete="CASCADE"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    publisher_or_owner: Mapped[str] = mapped_column(String(200), nullable=False)
    source_url_or_ref: Mapped[str] = mapped_column(Text, nullable=False)
    version_or_date: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    access_status: Mapped[str] = mapped_column(String(32), nullable=False, default="accessible")
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unreviewed")
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class LearnerStageProgress(Base):
    __tablename__ = "learner_stage_progress"
    __table_args__ = (
        UniqueConstraint("learner_id", "stage_id", name="uq_learner_stage_progress"),
        CheckConstraint("status IN ('available', 'in_progress', 'completed')", name="ck_stage_progress_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    learner_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("learners.id", ondelete="CASCADE"), nullable=False, index=True)
    stage_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("lessons_and_stages.id", ondelete="CASCADE"), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="available")
    reopened_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)


class LearningSession(Base):
    __tablename__ = "learning_sessions"
    __table_args__ = (
        UniqueConstraint("learner_id", "idempotency_key", name="uq_learning_sessions_idempotency"),
        CheckConstraint("status IN ('planned', 'started', 'paused', 'completed')", name="ck_learning_sessions_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    learner_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("learners.id", ondelete="CASCADE"), nullable=False, index=True)
    stage_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("lessons_and_stages.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="planned")
    planned_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    actual_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reflection: Mapped[str] = mapped_column(Text, nullable=False, default="")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)


class Artifact(Base):
    __tablename__ = "artifacts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'submitted', 'formative_feedback', 'revision_requested', 'revised', 'feedback_acknowledged')",
            name="ck_artifacts_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    learner_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("learners.id", ondelete="CASCADE"), nullable=False, index=True)
    stage_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("lessons_and_stages.id", ondelete="SET NULL"), nullable=True)
    goal_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("goals.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft")
    current_revision_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)


class ArtifactRevision(Base):
    __tablename__ = "artifact_revisions"
    __table_args__ = (
        UniqueConstraint("artifact_id", "version_number", name="uq_artifact_revisions_version"),
        CheckConstraint("author_type IN ('learner', 'ai_suggestion')", name="ck_artifact_revisions_author"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    learner_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("learners.id", ondelete="CASCADE"), nullable=False, index=True)
    artifact_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("artifacts.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    author_type: Mapped[str] = mapped_column(String(32), nullable=False)
    content_markdown: Mapped[str] = mapped_column(Text, nullable=False, default="")
    parent_revision_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("artifact_revisions.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class EvidenceItem(Base):
    __tablename__ = "evidence_items"
    __table_args__ = (
        CheckConstraint(
            "verification_status IN ('unreviewed', 'verified', 'stale', 'unavailable', 'rejected')",
            name="ck_evidence_verification",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    learner_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("learners.id", ondelete="CASCADE"), nullable=False, index=True)
    goal_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("goals.id", ondelete="SET NULL"), nullable=True)
    stage_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("lessons_and_stages.id", ondelete="SET NULL"), nullable=True)
    artifact_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("artifacts.id", ondelete="SET NULL"), nullable=True)
    material_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("materials.id", ondelete="SET NULL"), nullable=True)
    reference_url_or_note: Mapped[str] = mapped_column(Text, nullable=False)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unreviewed")
    reviewer_ref: Mapped[str | None] = mapped_column(String(200), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Assessment(Base):
    __tablename__ = "assessments"
    __table_args__ = (
        CheckConstraint("mode IN ('formative_only', 'rubric_assessed')", name="ck_assessments_mode"),
        CheckConstraint(
            "status IN ('not_started', 'in_progress', 'formative_feedback', 'rubric_assessed')",
            name="ck_assessments_status",
        ),
        CheckConstraint("assessor_type IN ('ai_coach', 'human')", name="ck_assessments_assessor"),
        CheckConstraint(
            "mode <> 'formative_only' OR (numeric_score IS NULL AND rubric_version IS NULL)",
            name="ck_assessments_formative_no_score",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    learner_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("learners.id", ondelete="CASCADE"), nullable=False, index=True)
    artifact_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("artifacts.id", ondelete="SET NULL"), nullable=True)
    stage_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("lessons_and_stages.id", ondelete="SET NULL"), nullable=True)
    mode: Mapped[str] = mapped_column(String(32), nullable=False, default="formative_only")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="formative_feedback")
    rubric_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    numeric_score: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    observations_json: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False, default=dict)
    assessor_type: Mapped[str] = mapped_column(String(32), nullable=False, default="ai_coach")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class VisibleMemoryItem(Base):
    __tablename__ = "visible_memory_items"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    learner_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("learners.id", ondelete="CASCADE"), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    source_record_type: Mapped[str] = mapped_column(String(64), nullable=False)
    source_record_id: Mapped[str] = mapped_column(String(128), nullable=False)
    last_confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)


class AiChatTranscript(Base):
    __tablename__ = "ai_chat_transcripts"
    __table_args__ = (
        CheckConstraint("role IN ('learner', 'assistant')", name="ck_ai_chat_transcripts_role"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    learner_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("learners.id", ondelete="CASCADE"), nullable=False, index=True)
    stage_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("lessons_and_stages.id", ondelete="SET NULL"), nullable=True)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    content_redacted: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class IdempotencyKey(Base):
    __tablename__ = "idempotency_keys"

    learner_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("learners.id", ondelete="CASCADE"), primary_key=True)
    endpoint_key: Mapped[str] = mapped_column(String(128), primary_key=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), primary_key=True)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    response_status: Mapped[int] = mapped_column(Integer, nullable=False)
    response_body: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AiUsageLedger(Base):
    """Stores redacted usage metrics only (no prompts, tokens, or secrets).

    On full-account deletion (`FR-016`), `learner_id` is set to NULL (ON DELETE SET NULL)
    so aggregate cost reconciliation remains intact without retaining learner PII.
    """

    __tablename__ = "ai_usage_ledger"
    __table_args__ = (
        CheckConstraint(
            "outcome IN ('ok', 'rate_limited', 'quota_exceeded', 'provider_error')",
            name="ck_ai_usage_ledger_outcome",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    learner_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("learners.id", ondelete="SET NULL"), nullable=True, index=True)
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False, default=Decimal("0"))
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        CheckConstraint("actor_type IN ('learner', 'system', 'ai_tool')", name="ck_audit_actor_type"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    actor_learner_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("learners.id", ondelete="SET NULL"), nullable=True, index=True)
    actor_type: Mapped[str] = mapped_column(String(32), nullable=False)
    action: Mapped[str] = mapped_column(String(128), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(128), nullable=False)
    outcome: Mapped[str] = mapped_column(String(64), nullable=False)
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False)
    metadata_redacted: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class DataLifecycleRequest(Base):
    __tablename__ = "data_lifecycle_requests"
    __table_args__ = (
        CheckConstraint("kind IN ('export', 'delete_account')", name="ck_lifecycle_kind"),
        CheckConstraint("status IN ('requested', 'in_progress', 'completed', 'failed')", name="ck_lifecycle_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    learner_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("learners.id", ondelete="CASCADE"), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="requested")
    backup_expiry_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
