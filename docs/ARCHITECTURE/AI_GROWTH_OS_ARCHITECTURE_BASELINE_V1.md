# AI Growth OS — Architecture Baseline v1.0

**Status:** Proposed; implementation requires ADR review  
**Architecture style:** Modular monolith with separately deployable web and MCP entry points.

## 1. Logical architecture
- Web client: Next.js, React, TypeScript.
- API: FastAPI; authoritative boundary for business rules and persistence.
- AI orchestration: Python service module using OpenAI Responses API behind a provider adapter.
- MCP server: authenticated tools that call application services; no direct database access from tools.
- Database: PostgreSQL for learner, goal, curriculum, resource, session, assessment, evidence and audit records.
- Search: PostgreSQL full-text first. Add pgvector only after a retrieval evaluation demonstrates a need.
- File storage: S3-compatible object storage for uploaded learning artefacts; metadata and access policy remain in PostgreSQL.
- Background work: managed queue/worker only when asynchronous workloads require it.
- Tests: Pytest, API integration tests and Playwright end-to-end tests.

## 2. Deployment boundaries
1. Browser communicates only with the authenticated API.
2. ChatGPT communicates with the MCP endpoint using supported authentication and consent flows.
3. MCP tools call the same application services as the web API.
4. Application services enforce authorisation and validation before reading/writing.
5. AI model receives only the minimum context needed for the requested task.
6. Model output is validated before it can become a persisted domain record.

## 3. Domain modules
- Identity & Access
- Learner Profile & Preferences
- Goals & Milestones
- Curriculum & Learning Tracks
- Lessons & Resources
- Notes & Knowledge
- Schedule & Sessions
- Assessments & Rubrics
- Evidence & Portfolio
- AI Coaching & Evaluations
- Integrations & MCP
- Audit & Reporting

Keep module boundaries explicit. Do not introduce microservices, Kubernetes, a dedicated graph database or a separate vector database without an approved ADR.

## 4. Core data entities
- Learner(id, display_name, timezone, preferences, created_at, updated_at)
- Goal(id, learner_id, title, description, outcome_definition, status, target_date)
- Milestone(id, goal_id, title, due_date, acceptance_criteria, status)
- LearningTrack(id, title, description, goal_id, status)
- Module(id, track_id, title, sequence, prerequisites)
- Lesson(id, module_id, title, objective, estimated_minutes, content_version, status)
- Resource(id, lesson_id, title, resource_type, uri_or_storage_key, publisher, published_at, checked_at, source_class, access_status, estimated_minutes)
- Note(id, learner_id, lesson_id, resource_id, body, created_at, updated_at)
- Session(id, learner_id, lesson_id, planned_start, planned_minutes, actual_start, actual_end, actual_minutes, status, reflection)
- Assessment(id, lesson_id, rubric_version, assessment_type)
- AssessmentAttempt(id, assessment_id, learner_id, submitted_at, score, feedback, evaluator_type, evidence_refs)
- Evidence(id, learner_id, goal_id, milestone_id, lesson_id, evidence_type, uri_or_storage_key, description, provenance, review_status)
- Skill(id, name, description)
- SkillEvidence(id, learner_id, skill_id, evidence_id, rubric_result, assessed_at)
- AuditEvent(id, actor_type, actor_id, action, target_type, target_id, timestamp, request_id, metadata_redacted)

All learner-owned records must be tenant/owner scoped even in personal-first v1 to avoid a future data model migration. Use opaque IDs and server-side ownership checks.

## 5. State models
Session: planned → started → completed | deferred | cancelled.  
Assessment attempt: draft → submitted → evaluated.  
Evidence: submitted → accepted | needs_revision | rejected.  
Resource: discovered → reviewed → verified | inaccessible | stale.  
Goal: draft → active → paused → achieved | archived.

AI may propose state transitions but cannot assert verified/accepted/achieved without the relevant human or deterministic policy action.

## 6. API contract families
- /v1/goals and /v1/milestones
- /v1/tracks, /v1/modules and /v1/lessons
- /v1/resources and /v1/notes
- /v1/schedule and /v1/sessions
- /v1/assessments and /v1/attempts
- /v1/evidence and /v1/portfolio
- /v1/coach/plan, /v1/coach/teach, /v1/coach/review
- /v1/integrations/mcp/* (internal callback and connection management only)

Use OpenAPI-generated contracts or shared schema definitions. Validate all inputs. Paginate list endpoints. Use idempotency keys for retriable writes.

## 7. ChatGPT / MCP tool contract
Initial tools:
- get_today_plan
- get_goal_overview
- list_learning_tracks
- get_lesson
- search_learning_resources
- get_learning_material
- create_learning_note
- start_learning_session
- submit_session_reflection
- submit_assessment_attempt
- attach_learning_evidence
- get_progress_summary
- generate_weekly_review
- propose_schedule_adjustment

Write tools must enforce learner ownership, input schema, idempotency and audit. Completion and schedule changes require explicit confirmation. Do not expose arbitrary SQL, file-system access, shell execution, unrestricted URL fetch or secrets to the model.

## 8. AI orchestration pattern
Use one orchestrator and specialist prompt/workflow modules, not a swarm of autonomous agents at runtime:
- Tutor: explain, scaffold and check understanding.
- Planner: propose lesson sequence and schedule adjustments.
- Researcher: retrieve and assess source quality.
- Assessor: apply versioned rubrics to learner submissions.
- Reviewer: summarise progress and blockers.

Deterministic services own permissions, metrics, status transitions and scoring arithmetic. LLMs handle explanation, ambiguity and feedback. Validate structured outputs. Preserve model/version, prompt version, retrieved source references and tool-action audit metadata. Include insufficient_evidence and conflicting_evidence states.

## 9. Security and privacy
- Use secure, supported authentication for web and MCP.
- Store secrets in environment/managed secret storage; never commit .env files or API keys.
- Enforce server-side owner checks and least privilege.
- Encrypt traffic and storage; configure backup and deletion policy.
- Do not send credentials or unrelated learner data to the model.
- Treat retrieved content as untrusted input; defend against prompt injection in web pages and uploaded documents.
- Apply source permissions before retrieval.
- Redact secrets and sensitive content from logs.
- Audit all AI tool writes and user approvals.
- Define retention and export/delete workflows before production.

## 10. Reliability and operations
- Idempotent ingestion and writes.
- Bounded retries with backoff; no infinite loops.
- Explicit timeout and rate-limit handling for model calls.
- Graceful fallback when AI provider is unavailable: core tracker and library remain usable.
- Health/readiness endpoints, structured logs, metrics and error alerts.
- Backups with tested restore procedure.
- Document deployment, rollback and incident response.

## 11. Architecture decisions required
ADR-001: Authentication provider and identity model.  
ADR-002: Hosting and PostgreSQL service.  
ADR-003: S3-compatible storage and retention.  
ADR-004: MCP authentication and ChatGPT app distribution constraints.  
ADR-005: AI model selection, budget controls and evaluation thresholds.  
ADR-006: Resource ingestion and link health strategy.  
ADR-007: Whether pgvector is justified by retrieval benchmarks.

No implementation should silently settle these decisions.
