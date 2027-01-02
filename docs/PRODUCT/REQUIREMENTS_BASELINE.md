# Requirements Baseline v0.2 — proposed for approval

Trace approved product decisions to `PRODUCT_DECISIONS.md` and the first case study to `SCENARIOS/AI_SUPPORT_COPILOT.md`. This baseline is a planning proposal; implementation acceptance details remain subject to Product Owner review.

| ID | Requirement | Acceptance evidence |
|---|---|---|
| FR-001 | Manage learner goals and milestones | Create, update, complete, and review goals/milestones; changes and history persist under the authorised learner. |
| FR-002 | Organize tracks, modules, lessons, and case stages | Dashboard and learning path show the approved hierarchy, current state, prerequisites, and next action. |
| FR-003 | Maintain a source-aware material library | Each material record includes title, publisher/owner, URL or file reference, version/date, access state, and verification status; stale/unavailable sources are visible. |
| FR-004 | Track learning sessions and state | Planned, started, paused, and completed states are distinct; duration and reflection persist; retries are idempotent. |
| FR-005 | Save, revise, and export learner artifacts | Drafts and revisions persist with authorship and timestamps; AI suggestions are distinct from learner text; learners can export their artifacts. |
| FR-006 | Record evidence and provenance | Evidence links to its source, case stage, artifact, and relevant goal; verification status and reviewer are visible; no unsupported mastery claim is created. |
| FR-007 | Assess work against explicit criteria | Until a Product Owner-approved rubric exists, feedback is formative only and includes observations/questions without a score, pass, or mastery claim; once approved, attempts map to rubric criteria and cite case evidence. |
| FR-008 | Provide a bounded AI coach | Coach offers configured hint, Socratic, planning, and review modes; labels sourced facts vs generated advice; missing/conflicting evidence yields a question or escalation, not invention. |
| FR-009 | Provide governed learning skills and agents | Each versioned skill/agent has a purpose, allowed inputs/actions, output contract, source/uncertainty behavior, and audit events; consequential changes require learner confirmation. |
| FR-010 | Generate weekly review from history | Review summaries derive only from persisted sessions, artifacts, and assessments; learner can correct an error or dismiss a suggestion. |
| FR-011 | Provide an evidence-backed dashboard | Goal, stage, next action, blockers, and progress match persisted records; dashboard does not infer progress from chat or fabricate scores. |
| FR-012 | Preserve learning history and editable memory | Structured events persist separately from optional chat transcripts; visible memory includes provenance/last-confirmed date and can be corrected/deleted. |
| FR-013 | Provide self-service identity and enforce data isolation | A learner can self-register without an invitation, verify their email before accessing private records, sign in/out, recover access, and revoke sessions using the approved identity design. Before implementation is `agent-ready`, the identity threat model defines enforceable registration-abuse controls and measurable thresholds; tests verify threshold enforcement and safe recovery behavior. Every private API operation requires an authenticated learner and server-side ownership. Tests prove anonymous/unverified denial, cross-account read/write denial, owner-identifier tampering denial, and session revocation. Organization/team tenancy is out of scope. |
| FR-014 | Provide durable product APIs | Domain APIs use versioned request/response contracts, input validation, idempotent retried writes, and useful error states; browser code cannot bypass authorization. |
| FR-015 | Bound model-provider behavior and cost | Model calls use a server-side adapter; provider/model, usage, latency, and error are accounted for without logging secrets or sensitive prompt payloads; rate/cost limits and provider failure behavior are enforced. |
| FR-016 | Support export and deletion | Learner can request an export and deletion; the system explains scope and completion; deletion behavior includes derived memory and retention exceptions approved by policy. |
| FR-017 | Support authenticated MCP tools if included in release | MCP calls reuse application identity and domain authorization; tool schemas and allowed state changes are explicit; denial and consent paths are testable. |

## Non-functional requirements

- **Security:** threat-model registration abuse, authentication, session handling, per-user authorization, prompt injection, source handling, secrets, uploads, tool calls, and audit redaction. No raw model key in browser code or Git.
- **Privacy:** minimize model inputs; choose transcript retention, data residency, deletion, and provider terms before real personal data is used.
- **Data protection:** approve encryption at rest/in transit, session/token lifecycle, private object access, URL-fetch/SSRF boundaries, backup retention, deletion semantics across backups/caches, and recovery targets before production.
- **Secure delivery:** CI must include dependency/vulnerability checks, static security analysis, and secret scanning appropriate to the selected stack.
- **Accessibility:** WCAG 2.2 AA target; keyboard, focus, screen reader, contrast, and reduced-motion behavior included in acceptance tests.
- **Reliability:** explicit save status, recoverable partial failures, idempotency, bounded retries, backup/restore, and rollback.
- **Performance:** define measurable budgets after deployment context and representative workloads are agreed.
- **Observability:** correlate API, agent, assessment, and data lifecycle events without logging tokens or sensitive prompt content.
- **AI quality:** evaluate source support, correctness, refusal/escalation, tool authorization, prompt injection, uncertainty, and provider failure. No learner capability claim from completion alone.
- **Cost:** set model and cloud spending caps and alerts; behavior at quota exhaustion must be user-visible and safe.

## State semantics

Use separate state machines; completing activity never implies mastery.

| Record | States | Transition rule |
|---|---|---|
| Journey stage | available → in_progress → completed; completed stages may be reopened for revision | Completion means required stage work is submitted and reflection is recorded, not that the learner demonstrated mastery. |
| Session | planned → started ↔ paused → completed | Start/pause/resume/complete events persist; retries are idempotent and elapsed time is not invented. |
| Artifact | draft → submitted → formative_feedback → (revision_requested → revised → submitted) or feedback_acknowledged | Preserve prior versions and learner/AI authorship; learners are not forced to change work when no revision is needed; no artifact becomes “mastered” from model feedback alone. |
| Assessment | not_started → in_progress → formative_feedback; later, rubric_assessed when an approved rubric exists | Formal score/pass is unavailable until the rubric and threshold are approved; retain attempts and assessor/version metadata. Introducing a rubric does not silently rescore old attempts. |
| Evidence | unreviewed → verified, stale, unavailable, or rejected | Verification requires an identified reviewer or explicit verification method and source; a link alone is not verified capability. |

## Open decisions blocking implementation

1. **Platform direction decided (ADR-0007, 2027-01-02):** Codespaces + local PostgreSQL (synthetic data only) for dev/preview; Google Cloud Run + Cloud SQL for PostgreSQL as the durable production candidate (no cloud resources or billing authorized yet). **Still open:** exact identity provider, data residency, billing account owner, monthly spend cap/alerts, and durable backup policy.
2. Transcript retention and the exact visible-memory lifecycle.
3. Curated case materials, scenario branches, assessment rubric, and numeric launch thresholds.
4. Whether authenticated MCP is part of the first production release or a later release.

