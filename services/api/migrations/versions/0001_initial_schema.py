"""Initial Phase 0 schema matching DOMAIN_MODEL_AND_MIGRATIONS.md.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2027-01-02
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "learners",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("auth_subject", sa.String(255), nullable=False, unique=True),
        sa.Column("email", sa.String(320), nullable=False, unique=True),
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending_verification"),
        sa.Column("transcripts_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('active', 'pending_verification', 'deletion_requested', 'deleted')",
            name="ck_learners_status",
        ),
    )

    op.create_table(
        "learner_sessions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("learner_id", sa.Uuid(), sa.ForeignKey("learners.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(128), nullable=False, unique=True),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_learner_sessions_learner_id", "learner_sessions", ["learner_id"])

    op.create_table(
        "goals",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("learner_id", sa.Uuid(), sa.ForeignKey("learners.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("outcome_statement", sa.Text(), nullable=False, server_default=""),
        sa.Column("target_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('active', 'paused', 'completed', 'archived')", name="ck_goals_status"),
    )
    op.create_index("ix_goals_learner_id", "goals", ["learner_id"])

    op.create_table(
        "milestones",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("learner_id", sa.Uuid(), sa.ForeignKey("learners.id", ondelete="CASCADE"), nullable=False),
        sa.Column("goal_id", sa.Uuid(), sa.ForeignKey("goals.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="planned"),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('planned', 'in_progress', 'completed', 'blocked')", name="ck_milestones_status"),
    )
    op.create_index("ix_milestones_learner_id", "milestones", ["learner_id"])
    op.create_index("ix_milestones_goal_id", "milestones", ["goal_id"])

    op.create_table(
        "curriculum_tracks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("slug", sa.String(120), nullable=False),
        sa.Column("version", sa.String(32), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("audience", sa.String(200), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.UniqueConstraint("slug", "version", name="uq_curriculum_tracks_slug_version"),
        sa.CheckConstraint("status IN ('draft', 'active', 'archived')", name="ck_tracks_status"),
    )

    op.create_table(
        "curriculum_modules",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("track_id", sa.Uuid(), sa.ForeignKey("curriculum_tracks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
    )
    op.create_index("ix_curriculum_modules_track_id", "curriculum_modules", ["track_id"])

    op.create_table(
        "lessons_and_stages",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("module_id", sa.Uuid(), sa.ForeignKey("curriculum_modules.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False, server_default="case_stage"),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("prerequisites", sa.JSON(), nullable=False),
        sa.Column("expected_artifact_prompt", sa.Text(), nullable=False, server_default=""),
        sa.CheckConstraint("kind IN ('lesson', 'case_stage')", name="ck_lessons_kind"),
    )
    op.create_index("ix_lessons_and_stages_module_id", "lessons_and_stages", ["module_id"])

    op.create_table(
        "materials",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("learner_id", sa.Uuid(), sa.ForeignKey("learners.id", ondelete="CASCADE"), nullable=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("publisher_or_owner", sa.String(200), nullable=False),
        sa.Column("source_url_or_ref", sa.Text(), nullable=False),
        sa.Column("version_or_date", sa.String(64), nullable=False, server_default=""),
        sa.Column("access_status", sa.String(32), nullable=False, server_default="accessible"),
        sa.Column("verification_status", sa.String(32), nullable=False, server_default="unreviewed"),
        sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.CheckConstraint("access_status IN ('accessible', 'unavailable', 'restricted')", name="ck_materials_access"),
        sa.CheckConstraint(
            "verification_status IN ('unreviewed', 'verified', 'stale', 'rejected')",
            name="ck_materials_verification",
        ),
    )
    op.create_index("ix_materials_learner_id", "materials", ["learner_id"])

    op.create_table(
        "learner_stage_progress",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("learner_id", sa.Uuid(), sa.ForeignKey("learners.id", ondelete="CASCADE"), nullable=False),
        sa.Column("stage_id", sa.Uuid(), sa.ForeignKey("lessons_and_stages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="available"),
        sa.Column("reopened_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("learner_id", "stage_id", name="uq_learner_stage_progress"),
        sa.CheckConstraint("status IN ('available', 'in_progress', 'completed')", name="ck_stage_progress_status"),
    )
    op.create_index("ix_learner_stage_progress_learner_id", "learner_stage_progress", ["learner_id"])

    op.create_table(
        "learning_sessions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("learner_id", sa.Uuid(), sa.ForeignKey("learners.id", ondelete="CASCADE"), nullable=False),
        sa.Column("stage_id", sa.Uuid(), sa.ForeignKey("lessons_and_stages.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="planned"),
        sa.Column("planned_minutes", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("actual_minutes", sa.Integer(), nullable=True),
        sa.Column("reflection", sa.Text(), nullable=False, server_default=""),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("idempotency_key", sa.String(128), nullable=True),
        sa.UniqueConstraint("learner_id", "idempotency_key", name="uq_learning_sessions_idempotency"),
        sa.CheckConstraint("status IN ('planned', 'started', 'paused', 'completed')", name="ck_learning_sessions_status"),
    )
    op.create_index("ix_learning_sessions_learner_id", "learning_sessions", ["learner_id"])

    op.create_table(
        "artifacts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("learner_id", sa.Uuid(), sa.ForeignKey("learners.id", ondelete="CASCADE"), nullable=False),
        sa.Column("stage_id", sa.Uuid(), sa.ForeignKey("lessons_and_stages.id", ondelete="SET NULL"), nullable=True),
        sa.Column("goal_id", sa.Uuid(), sa.ForeignKey("goals.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="draft"),
        sa.Column("current_revision_id", sa.Uuid(), nullable=True),
        sa.CheckConstraint(
            "status IN ('draft', 'submitted', 'formative_feedback', 'revision_requested', 'revised', 'feedback_acknowledged')",
            name="ck_artifacts_status",
        ),
    )
    op.create_index("ix_artifacts_learner_id", "artifacts", ["learner_id"])

    op.create_table(
        "artifact_revisions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("learner_id", sa.Uuid(), sa.ForeignKey("learners.id", ondelete="CASCADE"), nullable=False),
        sa.Column("artifact_id", sa.Uuid(), sa.ForeignKey("artifacts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("author_type", sa.String(32), nullable=False),
        sa.Column("content_markdown", sa.Text(), nullable=False, server_default=""),
        sa.Column("parent_revision_id", sa.Uuid(), sa.ForeignKey("artifact_revisions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("artifact_id", "version_number", name="uq_artifact_revisions_version"),
        sa.CheckConstraint("author_type IN ('learner', 'ai_suggestion')", name="ck_artifact_revisions_author"),
    )
    op.create_index("ix_artifact_revisions_learner_id", "artifact_revisions", ["learner_id"])
    op.create_index("ix_artifact_revisions_artifact_id", "artifact_revisions", ["artifact_id"])

    op.create_table(
        "evidence_items",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("learner_id", sa.Uuid(), sa.ForeignKey("learners.id", ondelete="CASCADE"), nullable=False),
        sa.Column("goal_id", sa.Uuid(), sa.ForeignKey("goals.id", ondelete="SET NULL"), nullable=True),
        sa.Column("stage_id", sa.Uuid(), sa.ForeignKey("lessons_and_stages.id", ondelete="SET NULL"), nullable=True),
        sa.Column("artifact_id", sa.Uuid(), sa.ForeignKey("artifacts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("material_id", sa.Uuid(), sa.ForeignKey("materials.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reference_url_or_note", sa.Text(), nullable=False),
        sa.Column("verification_status", sa.String(32), nullable=False, server_default="unreviewed"),
        sa.Column("reviewer_ref", sa.String(200), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "verification_status IN ('unreviewed', 'verified', 'stale', 'unavailable', 'rejected')",
            name="ck_evidence_verification",
        ),
    )
    op.create_index("ix_evidence_items_learner_id", "evidence_items", ["learner_id"])

    op.create_table(
        "assessments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("learner_id", sa.Uuid(), sa.ForeignKey("learners.id", ondelete="CASCADE"), nullable=False),
        sa.Column("artifact_id", sa.Uuid(), sa.ForeignKey("artifacts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("stage_id", sa.Uuid(), sa.ForeignKey("lessons_and_stages.id", ondelete="SET NULL"), nullable=True),
        sa.Column("mode", sa.String(32), nullable=False, server_default="formative_only"),
        sa.Column("status", sa.String(32), nullable=False, server_default="formative_feedback"),
        sa.Column("rubric_version", sa.String(64), nullable=True),
        sa.Column("numeric_score", sa.Numeric(6, 2), nullable=True),
        sa.Column("observations_json", sa.JSON(), nullable=False),
        sa.Column("assessor_type", sa.String(32), nullable=False, server_default="ai_coach"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("mode IN ('formative_only', 'rubric_assessed')", name="ck_assessments_mode"),
        sa.CheckConstraint(
            "status IN ('not_started', 'in_progress', 'formative_feedback', 'rubric_assessed')",
            name="ck_assessments_status",
        ),
        sa.CheckConstraint("assessor_type IN ('ai_coach', 'human')", name="ck_assessments_assessor"),
        sa.CheckConstraint(
            "mode <> 'formative_only' OR (numeric_score IS NULL AND rubric_version IS NULL)",
            name="ck_assessments_formative_no_score",
        ),
    )
    op.create_index("ix_assessments_learner_id", "assessments", ["learner_id"])

    op.create_table(
        "visible_memory_items",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("learner_id", sa.Uuid(), sa.ForeignKey("learners.id", ondelete="CASCADE"), nullable=False),
        sa.Column("category", sa.String(64), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("source_record_type", sa.String(64), nullable=False),
        sa.Column("source_record_id", sa.String(128), nullable=False),
        sa.Column("last_confirmed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_visible_memory_items_learner_id", "visible_memory_items", ["learner_id"])

    op.create_table(
        "ai_chat_transcripts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("learner_id", sa.Uuid(), sa.ForeignKey("learners.id", ondelete="CASCADE"), nullable=False),
        sa.Column("stage_id", sa.Uuid(), sa.ForeignKey("lessons_and_stages.id", ondelete="SET NULL"), nullable=True),
        sa.Column("role", sa.String(32), nullable=False),
        sa.Column("content_redacted", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("role IN ('learner', 'assistant')", name="ck_ai_chat_transcripts_role"),
    )
    op.create_index("ix_ai_chat_transcripts_learner_id", "ai_chat_transcripts", ["learner_id"])

    op.create_table(
        "idempotency_keys",
        sa.Column("learner_id", sa.Uuid(), sa.ForeignKey("learners.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("endpoint_key", sa.String(128), primary_key=True),
        sa.Column("idempotency_key", sa.String(128), primary_key=True),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("response_status", sa.Integer(), nullable=False),
        sa.Column("response_body", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "ai_usage_ledger",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("learner_id", sa.Uuid(), sa.ForeignKey("learners.id", ondelete="SET NULL"), nullable=True),
        sa.Column("correlation_id", sa.String(64), nullable=False),
        sa.Column("provider", sa.String(64), nullable=False),
        sa.Column("model", sa.String(128), nullable=False),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completion_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("estimated_cost_usd", sa.Numeric(12, 6), nullable=False, server_default="0"),
        sa.Column("latency_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("outcome", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "outcome IN ('ok', 'rate_limited', 'quota_exceeded', 'provider_error')",
            name="ck_ai_usage_ledger_outcome",
        ),
    )
    op.create_index("ix_ai_usage_ledger_learner_id", "ai_usage_ledger", ["learner_id"])

    op.create_table(
        "audit_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("actor_learner_id", sa.Uuid(), sa.ForeignKey("learners.id", ondelete="SET NULL"), nullable=True),
        sa.Column("actor_type", sa.String(32), nullable=False),
        sa.Column("action", sa.String(128), nullable=False),
        sa.Column("resource_type", sa.String(64), nullable=False),
        sa.Column("resource_id", sa.String(128), nullable=False),
        sa.Column("outcome", sa.String(64), nullable=False),
        sa.Column("correlation_id", sa.String(64), nullable=False),
        sa.Column("metadata_redacted", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("actor_type IN ('learner', 'system', 'ai_tool')", name="ck_audit_actor_type"),
    )
    op.create_index("ix_audit_events_actor_learner_id", "audit_events", ["actor_learner_id"])

    op.create_table(
        "data_lifecycle_requests",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("learner_id", sa.Uuid(), sa.ForeignKey("learners.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="requested"),
        sa.Column("backup_expiry_note", sa.Text(), nullable=False, server_default=""),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("kind IN ('export', 'delete_account')", name="ck_lifecycle_kind"),
        sa.CheckConstraint("status IN ('requested', 'in_progress', 'completed', 'failed')", name="ck_lifecycle_status"),
    )
    op.create_index("ix_data_lifecycle_requests_learner_id", "data_lifecycle_requests", ["learner_id"])


def downgrade() -> None:
    for table in (
        "data_lifecycle_requests",
        "audit_events",
        "ai_usage_ledger",
        "idempotency_keys",
        "ai_chat_transcripts",
        "visible_memory_items",
        "assessments",
        "evidence_items",
        "artifact_revisions",
        "artifacts",
        "learning_sessions",
        "learner_stage_progress",
        "materials",
        "lessons_and_stages",
        "curriculum_modules",
        "curriculum_tracks",
        "milestones",
        "goals",
        "learner_sessions",
        "learners",
    ):
        op.drop_table(table)
