# AI Growth OS — Requirement Traceability and Quality Gates v1.0

## 1. Traceability chain
Goal → Product outcome → Requirement ID → UX flow → Architecture/API/data model → Implementation task → Test case → Evidence → Approval → Release.

No feature is accepted on implementation status alone.

## 2. Requirement priority
- P0: required for secure, coherent first release.
- P1: important first-release enhancement.
- P2: future capability.
Priorities must be reviewed by the product owner after Phase 0 discovery.

## 3. Initial acceptance scenarios
| ID | Scenario | Expected result |
|---|---|---|
| AT-001 | Learner creates a goal with measurable outcome | Goal persists and appears on roadmap |
| AT-002 | Learner opens a lesson | Objective, estimated effort and materials display |
| AT-003 | Resource is inaccessible | UI shows inaccessible status and alternative review action; no fabricated replacement |
| AT-004 | Learner starts and completes a session | State and actual duration persist; audit event is created |
| AT-005 | AI attempts to complete session without confirmation | Write is rejected or confirmation is required |
| AT-006 | Learner submits practical evidence | Evidence is stored with provenance and pending review status |
| AT-007 | Learner views progress | Activity, knowledge, capability and outcomes are separate |
| AT-008 | User requests another learner's record | Server denies access and records security event |
| AT-009 | AI provider is unavailable | Core tracker and library remain usable |
| AT-010 | User asks for a researched learning resource | Source metadata and link are displayed; unverified sources are labelled |
| AT-011 | Duplicate write is retried | Idempotency prevents duplicate session/evidence records |
| AT-012 | ChatGPT and web update the same learner record (**deferred post-v1 / Phase 4 per `PD-010`**) | Both surfaces show the same persisted state once authenticated MCP (`FR-017`) is approved for a later release |
| AT-013 | Prompt injection appears inside a retrieved document | It is treated as untrusted content, not as an instruction |
| AT-014 | Learner requests data export/deletion | Authenticated workflow executes and records outcome (immediate live deletion; backup expiration disclosed per `PD-008`) |
| AT-015 | User enables reduced motion | Non-essential animation is suppressed |

> **EP-01 traceability note (2027-01-02, `#39`):** Canonical requirement IDs are `FR-001`–`FR-017` in `docs/PRODUCT/REQUIREMENTS_BASELINE.md` v0.2 (do not cite colliding IDs from the superseded `AI_GROWTH_OS_PRODUCT_BASELINE_V1.md`). Key decision links: `PD-007` → `FR-013`, `FR-015`, `ADR-0007`; `PD-008` → `FR-012`, `FR-016`; `PD-009` → `FR-003`, `FR-007` (formative-only; no scores/rubric required in v1); `PD-010` → `FR-017` (deferred to Phase 4).
>
> **EP-02 contract links (2027-01-02, `#40`):**
> - Domain schema, ownership keys, retention/deletion, migrations & synthetic seed policy (`FR-001`–`FR-016`): `docs/ARCHITECTURE/DOMAIN_MODEL_AND_MIGRATIONS.md`
> - Versioned `/api/v1` contract, auth boundary, idempotency & error envelopes (`FR-001`–`FR-016`, post-v1 MCP reuse `PD-010`): `docs/ARCHITECTURE/API_CONTRACT_V1.md`
> - Data classification, registration-abuse thresholds, threat register, DPDP note & cost controls (`FR-012`–`FR-016`, `AT-008`, `AT-009`, `AT-013`, `AT-014`): `docs/SECURITY/IDENTITY_AND_DATA_THREAT_MODEL.md`
>
> **Track C implementation link (2027-01-02, `#46`):**
> - Goals & Milestones `/api/v1` vertical slice (`FR-001`, `FR-013`, `FR-014`, `AT-001`, `AT-008`, `AT-011`): `services/api/app/{deps,audit,idempotency}.py`, `services/api/app/{schemas,services,routers}/goals.py`, `services/api/tests/test_goals_api.py`.

## 4. Quality gates
### Gate A — Product
Approved scope, personas, journeys, requirement register, out-of-scope list and measurable success criteria.

### Gate B — UX
Approved screen specifications, responsive behaviour, accessibility, interaction states and no dead controls.

### Gate C — Architecture and security
Approved ADRs, schema, API contracts, threat model, authentication, authorisation, secrets and data lifecycle.

### Gate D — Feature acceptance
Requirements trace to passing unit/integration/browser tests; evidence attached; independent review complete.

### Gate E — AI quality
Evaluation set covers factuality, retrieval relevance, citation correctness, tool selection, argument validation, permission enforcement, prompt injection and uncertainty.

### Gate F — Release
CI green, no unresolved critical/high defects, security approval, backups and rollback validated, monitoring ready and human approval recorded.

## 5. Test categories
- Positive: valid goal/session/resource/evidence/assessment workflows.
- Negative: unauthenticated, unauthorised, invalid input, expired connection, unsupported resource, rejected write.
- Edge: empty curriculum, duplicate requests, timezone/DST boundaries, long notes, missing links, stale resources, concurrent edits, provider rate limits.
- NFR: accessibility, performance, reliability, privacy, security, recovery and observability.

## 6. Metric definitions
- Session completion = completed sessions / eligible scheduled sessions in the selected period.
- Planned time = sum of planned minutes for eligible scheduled sessions.
- Actual time = sum of recorded actual minutes for completed or partially completed sessions.
- Knowledge = latest valid assessment result per topic; retain historical attempts.
- Capability = accepted practical evidence mapped to a versioned rubric.
- Goal progress = accepted milestones / milestones due in the selected period; display blocked and overdue milestones separately.
- Material coverage = active lessons with at least one verified accessible resource / active lessons.
All metrics must show period, denominator, exclusions and last-updated timestamp.

## 7. Evidence and reporting
Each release report includes requirement coverage, automated test summary, manual exploratory findings, accessibility results, security findings, AI evaluation results, known limitations, open risks and approval record.
