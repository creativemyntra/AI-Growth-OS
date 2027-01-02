# Domain Model and Migrations Contract (Phase 0 / `EP-02`)

- **Status:** Draft contract for QA/Security review (`#40`) — **no application runtime, database, or cloud resource exists yet.**
- **Aligned with:** `PD-001`–`PD-010`, `FR-001`–`FR-017` (`docs/PRODUCT/REQUIREMENTS_BASELINE.md` v0.2), `ADR-0002`, `ADR-0003`, `ADR-0004`, `ADR-0007`.
- **Target database:** PostgreSQL (canonical relational store). Dev/preview runs local PostgreSQL in GitHub Codespaces with **synthetic data only**; production candidate is Google Cloud SQL for PostgreSQL (provisioning and billing remain unauthorized under `PD-007`).

## 1. Tenancy & Ownership Invariants

1. **Multi-learner, single-workspace model (`PD-005`, `PD-006`):** Every learner-owned table carries a non-null `learner_id` referencing `learners(id)`. Organization/team tenancy is explicitly **out of scope for v1**.
2. **Server-side ownership only (`FR-013`):** Queries against private records MUST include `WHERE learner_id = :authenticated_learner_id` derived strictly from the verified session/token — never from a request body, path parameter, or query parameter.
3. **No silent cascade loss:** State transitions are audited in `audit_events`. Deletion requests (`FR-016`) execute explicit, ordered live deletes and record a redacted completion event.

## 2. Canonical Relational Entities

| Table | Ownership | Key fields & constraints | State / lifecycle notes |
|---|---|---|---|
| `learners` | Self (`id`) | `id` (UUID PK), `auth_subject` (unique text, external IdP opaque ID), `email` (unique citext), `email_verified_at` (timestamptz, nullable), `status` (`active` \| `pending_verification` \| `deletion_requested` \| `deleted`), `transcripts_enabled` (bool, default `false`), `created_at`, `updated_at` | Private APIs deny access unless `email_verified_at IS NOT NULL` and `status = 'active'` (`PD-006`). |
| `learner_sessions` | `learner_id` FK | `id` (UUID PK), `learner_id`, `token_hash` (bytea/text unique — never raw token), `issued_at`, `expires_at`, `revoked_at` (nullable), `last_seen_at` | Supports explicit sign-out and session revocation (`FR-013`). |
| `goals` | `learner_id` FK | `id` (UUID PK), `learner_id`, `title`, `outcome_statement`, `target_date` (nullable), `status` (`active` \| `paused` \| `completed` \| `archived`), `created_at`, `updated_at` | `FR-001`. No autonomous status changes by AI. |
| `milestones` | `learner_id` FK, `goal_id` FK | `id` (UUID PK), `learner_id`, `goal_id`, `title`, `due_date` (nullable), `status` (`planned` \| `in_progress` \| `completed` \| `blocked`), `completed_at` (nullable) | `FR-001`, `FR-011`. |
| `curriculum_tracks` | Shared read-only (versioned) | `id` (UUID PK), `slug`, `version`, `title`, `audience`, `status` (`draft` \| `active` \| `archived`) | Seeded with synthetic support-copilot starter pack (`PD-009`). |
| `curriculum_modules` | Shared read-only | `id` (UUID PK), `track_id` FK, `ordinal`, `title`, `description` | Ordered hierarchy (`FR-002`). |
| `lessons_and_stages` | Shared read-only | `id` (UUID PK), `module_id` FK, `ordinal`, `kind` (`lesson` \| `case_stage`), `title`, `prerequisites` (JSONB array of IDs), `expected_artifact_prompt` | Maps to the 6-stage support-copilot case (`PD-002`, `PD-003`). |
| `materials` | Shared or `learner_id` nullable | `id` (UUID PK), `learner_id` (nullable = shared curriculum), `title`, `publisher_or_owner`, `source_url_or_ref`, `version_or_date`, `access_status` (`accessible` \| `unavailable` \| `restricted`), `verification_status` (`unreviewed` \| `verified` \| `stale` \| `rejected`), `is_synthetic` (bool) | `FR-003`. Stale/unavailable sources stay visible; never replaced with invented links. |
| `learner_stage_progress` | `learner_id` FK | `id` (UUID PK), `learner_id`, `stage_id` FK, `status` (`available` \| `in_progress` \| `completed`), `reopened_count`, `updated_at` | Separate from mastery (`FR-002`, `REQUIREMENTS_BASELINE.md` state semantics). |
| `learning_sessions` | `learner_id` FK | `id` (UUID PK), `learner_id`, `stage_id` FK (nullable), `status` (`planned` \| `started` \| `paused` \| `completed`), `planned_minutes`, `actual_minutes` (nullable), `reflection`, `started_at`, `completed_at`, `idempotency_key` (unique with `learner_id`) | `FR-004`. Retries are idempotent; elapsed time is never fabricated. |
| `artifacts` | `learner_id` FK | `id` (UUID PK), `learner_id`, `stage_id` FK (nullable), `goal_id` FK (nullable), `title`, `status` (`draft` \| `submitted` \| `formative_feedback` \| `revision_requested` \| `revised` \| `feedback_acknowledged`), `current_revision_id` (nullable) | `FR-005`. |
| `artifact_revisions` | `learner_id` FK, `artifact_id` FK | `id` (UUID PK), `learner_id`, `artifact_id`, `version_number` (int, unique per artifact), `author_type` (`learner` \| `ai_suggestion`), `content_markdown`, `parent_revision_id` (nullable), `created_at` | Preserves learner vs AI authorship and full revision history (`FR-005`). |
| `evidence_items` | `learner_id` FK | `id` (UUID PK), `learner_id`, `goal_id` FK (nullable), `stage_id` FK (nullable), `artifact_id` FK (nullable), `material_id` FK (nullable), `reference_url_or_note`, `verification_status` (`unreviewed` \| `verified` \| `stale` \| `unavailable` \| `rejected`), `reviewer_ref` (nullable), `verified_at` (nullable) | `FR-006`. A bare link never implies verified capability. |
| `assessments` | `learner_id` FK | `id` (UUID PK), `learner_id`, `artifact_id` FK (nullable), `stage_id` FK (nullable), `mode` (`formative_only` \| `rubric_assessed`), `status` (`not_started` \| `in_progress` \| `formative_feedback` \| `rubric_assessed`), `rubric_version` (nullable — must be `NULL` in v1 per `PD-009`), `numeric_score` (nullable — must be `NULL` when `mode = 'formative_only'`), `observations_json` (JSONB), `assessor_type` (`ai_coach` \| `human`), `created_at` | `FR-007`, `PD-009`. Check constraint: `mode <> 'formative_only' OR (numeric_score IS NULL AND rubric_version IS NULL)`. Future rubrics never silently rescore old attempts. |
| `visible_memory_items` | `learner_id` FK | `id` (UUID PK), `learner_id`, `category`, `content`, `source_record_type`, `source_record_id`, `last_confirmed_at`, `created_at`, `updated_at` | `FR-012`, `PD-008`. Directly editable and deletable by learner; never derived silently without provenance. |
| `ai_chat_transcripts` | `learner_id` FK | `id` (UUID PK), `learner_id`, `stage_id` FK (nullable), `role` (`learner` \| `assistant`), `content_redacted`, `created_at`, `expires_at` (`created_at + 30 days`) | `FR-012`, `PD-008`. **Optional** (only written when `learners.transcripts_enabled = true`). Purged by scheduled cleanup after `expires_at`. Never used to compute progress or mastery. |
| `idempotency_keys` | `learner_id` FK | `learner_id`, `endpoint_key`, `idempotency_key`, `request_hash`, `response_status`, `response_body` (JSONB), `created_at`, `expires_at` (24–72h) | PK `(learner_id, endpoint_key, idempotency_key)`. Rejects same key with different `request_hash` (`409 Conflict`). |
| `ai_usage_ledger` | `learner_id` FK (nullable) | `id` (UUID PK), `learner_id` (`ON DELETE SET NULL`), `correlation_id`, `provider`, `model`, `prompt_tokens`, `completion_tokens`, `estimated_cost_usd`, `latency_ms`, `outcome` (`ok` \| `rate_limited` \| `quota_exceeded` \| `provider_error`), `created_at` | `FR-015`. **No raw prompt payloads, tokens, or secrets stored.** De-identified (`learner_id = NULL`) on account deletion for aggregate cost reconciliation. |
| `audit_events` | `actor_learner_id` (nullable) | `id` (UUID PK), `actor_learner_id` (nullable, `ON DELETE SET NULL`), `actor_type` (`learner` \| `system` \| `ai_tool`), `action`, `resource_type`, `resource_id`, `outcome`, `correlation_id`, `metadata_redacted` (JSONB), `created_at` | Append-only audit trail without secrets or sensitive prompt content. |
| `data_lifecycle_requests` | `learner_id` FK | `id` (UUID PK), `learner_id`, `kind` (`export` \| `delete_account`), `status` (`requested` \| `in_progress` \| `completed` \| `failed`), `backup_expiry_note`, `requested_at`, `completed_at` (nullable) | `FR-016`, `PD-008`. Records immediate live deletion completion and 7–30 day backup expiration notice. |

## 3. Data Retention & Deletion Semantics (`PD-008`)

- **Individual deletion:** Learner can delete any `visible_memory_items` row or `ai_chat_transcripts` row immediately via API (`DELETE`); row is removed from the live primary database inside the request transaction.
- **Full account deletion (`POST /api/v1/privacy/deletions`):**
  1. Revokes all active `learner_sessions` immediately.
  2. Deletes all learner rows in `ai_chat_transcripts`, `visible_memory_items`, `evidence_items`, `assessments`, `artifact_revisions`, `artifacts`, `learning_sessions`, `learner_stage_progress`, `milestones`, `goals`, `idempotency_keys`, and learner-owned `materials` inside a transaction; de-identifies `ai_usage_ledger` rows (`learner_id = NULL`) for aggregate cost reconciliation without retaining PII; preserves only minimized, de-identified operational/security audit metadata in `audit_events`.
  3. Marks `learners.status = 'deleted'` and scrubs PII (`email`, `auth_subject`).
  4. Returns an explicit disclosure that **live records (transcripts, visible memory, and account data) are deleted immediately**, and **encrypted backups expire automatically within the approved 7–30 day backup retention window** (`PD-007`).

## 4. Migration & Rollback Strategy

- **Tooling:** Alembic (SQLAlchemy / Python) once `services/api/` is approved and scaffolded.
- **Discipline:**
  1. Forward-only versioned migrations committed under `services/api/migrations/versions/`; zero manual schema edits.
  2. Expand-and-contract pattern for breaking column changes (add nullable → backfill → enforce `NOT NULL` → drop legacy column in a subsequent release).
  3. Every migration must have a documented `downgrade()` tested against a local PostgreSQL instance with synthetic seed data **before** merging.
  4. Pre-migration backup snapshot required before applying migrations to any environment holding real learner data.
- **Rollback:** Revert application deployment first; run `downgrade()` only when verified lossless against the backup, otherwise roll forward with a corrective migration or restore from the latest verified daily backup.

## 5. Codespaces Synthetic Seed Policy

- `services/api/seeds/dev_synthetic.py` (to be created in a later approved slice) seeds:
  - 2 synthetic learner identities (`learner-a@example.invalid`, `learner-b@example.invalid`) strictly for cross-account isolation testing (`FR-013`).
  - The fictional, clearly labeled **support-copilot starter pack** (`PD-009`) with `is_synthetic = true` and explicit `verification_status` values covering `verified`, `stale`, and `unavailable` states.
- **Guardrail:** Seed scripts MUST refuse to run if `APP_ENV=production` or if the database host is not localhost/local Codespaces container.
