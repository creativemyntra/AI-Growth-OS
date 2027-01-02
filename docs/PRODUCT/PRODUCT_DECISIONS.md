# Product Decisions

This log records Product Owner-approved product choices. Material technical architecture choices belong in ADRs.

## PD-001: First-release audience

- **Status:** Approved
- **Decision:** Design the first complete learning journey for Product Managers and programme managers who are building AI products.
- **Rationale:** The Product Owner confirmed the recommended launch audience, which is closest to the stated need for realistic problems in AI-based product development.
- **Implications:** Initial scenarios and success measures center on PM/programme work in AI product development. AI career transition, AI leadership, and AI transformation remain broader audiences; their first-release journeys are not defined by this decision.
- **Source:** Product Owner confirmation in the product discovery conversation.

## PD-002: First end-to-end learning journey

- **Status:** Approved
- **Decision:** The first journey guides a PM through taking an AI feature from opportunity selection through risk and guardrails, evaluation, launch, and post-launch monitoring.
- **Rationale:** The Product Owner approved the recommended end-to-end scenario as the first practical learning journey for the selected audience.
- **Implications:** The course scenario should cover product decisions across the AI feature lifecycle and produce realistic work artifacts and observable evidence. Detailed scenario facts, lesson sequence, and assessment rubric remain to be designed.
- **Source:** Product Owner confirmation in the product discovery conversation.

## PD-003: First case study

- **Status:** Approved
- **Decision:** Use a customer-support copilot that drafts suggested replies from approved help content. A support agent reviews each draft and decides whether to edit, accept, or reject it before sending.
- **Rationale:** The Product Owner approved this recommended case as a concrete way to practice real PM decisions across the AI feature lifecycle.
- **Implications:** Learners must reason about source grounding, risk and guardrails, evaluation, launch, and monitoring. The case does not prescribe the product's model or retrieval architecture. Scenario facts and assessment criteria still need detailed design.
- **Source:** Product Owner confirmation in the product discovery conversation.

## PD-004: Case-study outcome balance

- **Status:** Approved
- **Decision:** The case-study product should help agents draft replies faster while maintaining answer correctness and human agent review.
- **Rationale:** The Product Owner approved this balance as the outcome for the first case.
- **Implications:** Measure workflow speed alongside answer quality and review behavior. Set numeric targets only after obtaining a baseline and agreeing risk tolerance.
- **Source:** Product Owner confirmation in the product discovery conversation.

## PD-005: First-release account and workspace model

- **Status:** Approved
- **Decision:** The first real release supports multiple separately authenticated learners, each with a private workspace. A learner cannot read or change another learner's records. Organization/team tenancy is not included by this decision.
- **Rationale:** The product is intended for PMs and programme managers as learners, so the first release needs to support distinct people and protect each person's learning history and work.
- **Implications:** Authentication, session lifecycle, tenant ownership, server-side authorization, and cross-account isolation must be designed before implementation. All private records and API operations are scoped to an authenticated learner. Codespaces may use synthetic development identities only; it is not production authentication.
- **Source:** Product Owner confirmation in the product planning conversation.

## PD-006: Learner account access

- **Status:** Approved
- **Decision:** Learners may create their own first-release account and private workspace without an invitation. Require email verification before access to private learning records and protect registration with proportionate abuse controls. Organization/team workspaces are not included.
- **Rationale:** The product is self-directed and should let an individual learner begin without a manual invitation step.
- **Implications:** Registration, verification, recovery, session revocation, rate limiting/abuse controls, and privacy-safe account lifecycle behavior are part of the identity slice. Authentication provider and sign-in method remain open technical decisions.
- **Source:** Product Owner confirmation in the product planning conversation.

## PD-007: Identity, data residency, spend cap, and backup policy

- **Status:** Approved
- **Decision:**
  - **Development/preview (now):** Use synthetic local development identities inside GitHub Codespaces (no external auth provider, no cloud billing, no real learner data).
  - **Production candidate (later, gated):** Use a managed OIDC/email-verification identity provider behind an application backend adapter (e.g., Firebase Auth / Google Identity Platform or Auth0/Clerk — exact vendor chosen before provisioning). Target India or a single primary region, confirmed before provisioning.
  - **Spend authorization:** **\$0 cloud spend is authorized now.** Creating any cloud resource or enabling billing requires separate Product Owner approval naming the billing account owner, monthly spend cap, alerts, and automatic spend stops.
  - **Backups:** Daily automated PostgreSQL backups with 7–30 day retention and a verified restore test are required before real learner data is stored.
- **Rationale:** Unblocks `EP-02` auth, ownership, and data-model contract design while keeping dev cost at \$0 and avoiding premature vendor or billing lock-in.
- **Implications:** Backend APIs must isolate identity behind an adapter; production provisioning, vendor choice, region lock, billing owner, and backup verification remain explicit release gates.
- **Source:** Product Owner confirmation for `#39` (`EP-01`, 2027-01-02).

## PD-008: Transcript retention and visible-memory lifecycle

- **Status:** Approved
- **Decision:** Store canonical learning history (goals, sessions, artifacts, revisions, evidence, assessments) in PostgreSQL separately from raw AI chat transcripts. Raw chat transcripts are **optional** with a **30-day rolling retention** and a learner toggle to disable or delete them; transcripts are never treated as proof of progress or mastery. Visible learner memory is stored separately with provenance (source record and last-confirmed date) and can be **inspected, edited, or deleted** by the learner at any time. Live deletion removes derived memory immediately; backup expiration occurs within the approved backup retention window and must be disclosed to the learner.
- **Rationale:** Minimizes privacy risk and storage cost while preserving learner control and an auditable learning history.
- **Implications:** `EP-02` schema, export/deletion APIs (`FR-012`, `FR-016`), and UI settings must implement separate tables/controls for transcripts vs visible memory and immediate live deletion semantics.
- **Source:** Product Owner confirmation for `#39` (`EP-01`, 2027-01-02).

## PD-009: Curated case materials, formative-only assessment, and launch thresholds

- **Status:** Approved
- **Decision:** The first release is **formative-only** (observations, evidence citations, and Socratic questions — **no numeric scores, pass/fail decisions, or mastery claims**) until the Product Owner explicitly approves a versioned rubric. Development and first-slice testing use a small, fictional, clearly labeled **synthetic support-copilot starter pack** (sample help articles and ticket prompts with explicit source metadata and verification status). Numeric launch thresholds remain **explicitly gated / TBD** until baseline measurements exist and must never be fabricated in code or docs.
- **Rationale:** Unblocks `EP-02` and the first vertical slice without inventing unapproved rubrics, scores, citations, or fake metrics.
- **Implications:** Assessment data model (`FR-007`) must support formative feedback without requiring a score or rubric ID, while leaving room for future versioned rubrics without silently rescoring past attempts.
- **Source:** Product Owner confirmation for `#39` (`EP-01`, 2027-01-02).

## PD-010: Authenticated MCP scope for v1

- **Status:** Approved
- **Decision:** **Defer authenticated MCP (`FR-017`) to post-v1 (Phase 4).** Design the `EP-02` backend domain APIs cleanly so MCP tools can reuse the same authentication and service layer in a later release.
- **Rationale:** Keeps v1 smaller, focused, and easier to secure (auth, data isolation, core learning loop, and formative AI coach first) without blocking future MCP integration.
- **Implications:** MCP implementation and ChatGPT sync are **out of scope for v1**; `AT-012` in traceability applies to the future Phase 4 release.
- **Source:** Product Owner confirmation for `#39` (`EP-01`, 2027-01-02).

