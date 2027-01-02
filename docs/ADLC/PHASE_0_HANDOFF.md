# Phase 0 Engineering Handoff

> **Current status note (2027-01-02):** This document records the original Phase 0 starter-archive handoff (`ai-growth-os-codex-starter.zip`) for historical context. Since then:
> - **Governed dispatcher foundation (Epic `#16`, closed)** is merged to `main` under `tools/dispatcher/` and `tests/dispatcher/` with CI checks in `.github/workflows/ci.yml` (`74/74` tests passing on `main`).
> - **Approved product decisions (`PD-001`–`PD-006`)** supersede single-learner / 10-hour-week starter assumptions: first release is multi-learner self-service accounts with email verification and private workspaces (no org/team tenancy) for PMs/programme managers using the customer-support copilot case. Canonical requirements are `FR-001`–`FR-017` in `docs/PRODUCT/REQUIREMENTS_BASELINE.md` v0.2.
> - **Approved platform direction (`ADR-0007`):** Codespaces + local PostgreSQL (synthetic data only) for dev/preview; Google Cloud Run + Cloud SQL for PostgreSQL as the durable production candidate. **No cloud resources or billing are authorized yet.**
> - **ADR numbering gap:** `docs/ADRs/0006-*.md` is absent on disk (files jump from `0005` to `0007`). Do not fabricate a retrospective ADR-0006 without an explicit Product Owner/Architecture decision.
> - **Active Track B backlog:** `#37` (epic), `#38` (this reconciliation), `#39` (`EP-01` remaining PO decisions), `#40` (`EP-02` Phase 0 foundation contract). Deferred dispatcher environment checks are tracked in `#36`.

Status: **historical starter snapshot; use `AGENTS.md`, `WORKFLOW.md`, `docs/PRODUCT/REQUIREMENTS_BASELINE.md`, and `docs/ADRs/0007-persistent-platform-and-hosting.md` for current state**  
Baseline: `ai-growth-os-codex-starter.zip`  
Scope: inspection and environment preparation only; no application features implemented yet (`apps/` and `services/` do not exist).

## Repository structure

```text
.
├── .devcontainer/                 # Codespaces image, features, post-create hook
├── .github/
│   ├── pull_request_template.md
│   └── workflows/ci.yml           # Baseline file-presence checks only
├── docs/
│   ├── ADLC/                      # Plan, backlog, DoD, this handoff
│   ├── AI/                        # Runtime agent contracts
│   ├── ARCHITECTURE/              # Proposed system overview
│   ├── PRODUCT/                   # Constitution and proposed requirements
│   ├── SECURITY/                  # Security baseline
│   └── UX/                        # Design direction
├── .env.example
├── .gitignore
├── AGENTS.md
├── CODEX.md
└── README.md
```

There are no `apps/`, `services/`, migrations, application tests, API contracts, or ADR records in the supplied archive. The README explicitly describes this as a governed starter rather than a production application.

## Development environment status

- Codespaces configuration exists at `.devcontainer/devcontainer.json`: Universal image, Node 22, Python 3.12, ports 3000 and 8000, and `.devcontainer/post-create.sh` as the post-create command.
- The post-create script upgrades pip, then installs Python and Node dependencies only if `services/api/requirements-dev.txt` and `apps/web/package.json` exist. Neither application directory nor manifest is in the starter, so those dependency installs currently skip.
- `.env.example` names a local PostgreSQL URL and blank OpenAI key. `.gitignore` ignores `.env` and `.env.*` while allowing `.env.example`.
- Codespaces was not launched in this local Windows workspace. Runtime readiness, port forwarding, database availability, and dependency installation are unverified.

## Gap analysis

| Area | Evidence in baseline | Gap / Phase 0 action |
|---|---|---|
| Product | Constitution defines a personal-first learning workspace and an initial release; requirements v0.1 are explicitly proposed. | Confirm users, outcomes, first-release scope, success measures, and acceptance evidence. The 10-hour weekly programme is in the constitution but needs PO confirmation as a product assumption. |
| Requirements | FR-001–FR-011 and NFR themes cover goals, curriculum, resources, tracking, evidence, assessment, progress, AI, reviews, MCP, export/deletion. | Turn high-level evidence into user journeys, edge cases, authorization rules, and measurable performance/reliability budgets. |
| Architecture | Proposed Next.js/React/TypeScript, FastAPI/Python, OpenAI Responses API, MCP, PostgreSQL, and private object storage. | Select no implementation details until ADRs resolve auth, data isolation, hosting, storage, service/API boundaries, and operational requirements. Current diagrams/contracts/schema are absent. |
| UX | Visual direction, navigation, dashboard priorities, and required states are described. | Validate journeys and accessibility approach; create interaction flows and responsive layouts before Phase 1. No designs or usability evidence are included. |
| Security/privacy | Baseline calls for authz, private evidence, prompt-injection defenses, data minimization, audit, rate limits, and lifecycle policies. | Create data classification and threat model; decide identity/OAuth and isolation model, upload constraints, retention/deletion behavior, and audit redaction rules before sensitive flows. |
| AI/MCP | Agent contracts define tutor, researcher, planner, assessor, and reviewer boundaries. | Specify source verification, tool schemas, consent, authentication, authorization, evaluations, and failure behavior. No live integration or evaluation set exists. |
| QA/release | Definition of Done and CI baseline exist. CI only checks three documentation files. | Add stack-specific lint/type/unit/integration/E2E/accessibility/security checks after application structure and toolchain are approved. No test suite or release pipeline is present. |

## ADR decisions recorded

The initial conservative decisions are recorded in `docs/ADRs/0001` through `0005`. Production identity, retention, hosting, and MCP authentication remain explicitly deferred.

| ADR | Decision to record | Required inputs / gate |
|---|---|---|
| ADR-001 Identity and workspace isolation | Authentication, authorization, personal-first ownership, and future multi-user boundary | PO confirms initial audience and access expectations; Security review |
| ADR-002 Data lifecycle and evidence storage | Data classification, storage location, upload constraints, retention, export, deletion, and audit | PO privacy expectations; threat model; hosting constraints |
| ADR-003 Domain/API boundary | Modular monolith boundaries, API conventions, schema/migrations, and idempotency | Approved requirements and key user journeys |
| ADR-004 AI service boundary | Provider adapter, minimum data sent, source handling, prompt/version management, evaluation, and failure policy | PO approves AI behavior and data use; Security review |
| ADR-005 MCP authentication and tools | Auth flow, scoped tool contracts, consent, and authorization reuse | PO approves ChatGPT/MCP scope; Security review |
| ADR-006 Runtime and delivery | Local/Codespaces dependencies, database provisioning, CI checks, hosting, and release controls | Architecture constraints and product release expectations |

## Prioritised backlog

Acceptance criteria below are proposed Phase 0 planning criteria. `FR-*` references point to `docs/PRODUCT/REQUIREMENTS_BASELINE.md`; that baseline remains proposed until approved.

| Priority | Work item | Dependencies | Acceptance criteria |
|---|---|---|---|
| P0 | Approve product baseline (EP-01; FR-001–FR-011) | None | PO records target user, first-release inclusion/exclusion, outcome measures, and approval or edits to each requirement; unresolved assumptions are explicit. |
| P0 | Define primary journeys and state behavior | Product baseline | Goal-to-learning-to-evidence and weekly-review journeys include empty, loading, error, permission, stale-resource, and partial-save cases; PO/UX approve flows. |
| P0 | Data classification and threat model | Product baseline; journeys | Data inventory and trust-boundary diagram cover user records, evidence files, resources, model inputs, MCP tools, tokens, and logs; risks have owners and mitigations. |
| P1 | Resolve ADR-001/002 identity and lifecycle | Product baseline; threat model | Auth, per-user authorization, isolation, evidence handling, retention, export, deletion, and audit decisions are recorded and reviewed by PO/Security. |
| P1 | Resolve ADR-003/004/005 architecture and AI/MCP contracts | Product baseline; journeys; threat model | Domain/API and AI/MCP contracts specify inputs, outputs, authz, state changes, idempotency, source status, uncertainty, and failure behavior; ADRs approved. |
| P1 | Prepare and validate Codespaces setup | Approved stack/ADRs | Codespace opens; documented services and dependencies install; configured ports and database path work; no secret is required in the repository. Record actual results. |
| P1 | Define QA and security gates | Approved requirements; stack | CI commands cover formatting/lint/type checks, unit/integration tests, critical browser journeys, accessibility, dependency/secret scanning, and security checks appropriate to the chosen stack; owners and failure policy documented. |
| P2 | Approve UX direction and first-slice acceptance | Product baseline; journeys; ADRs | Responsive shell and first user journey have approved states, accessibility criteria, acceptance criteria, and traceability to requirement IDs. |

No story points or dates are assigned because team capacity and delivery cadence are not provided.

## Test and security strategy

1. **Phase 0:** validate documentation/config syntax and the baseline CI file-presence checks. Report these separately from application tests.
2. **After stack approval:** add formatting, lint, strict type checks, unit tests for domain rules, API/integration tests for persistence and authorization, and browser tests for the approved core journeys.
3. **AI/MCP:** maintain evaluation cases for grounding/source attribution, uncertainty, tool selection, authorization denial, state transitions, and prompt-injection attempts. Verify that attendance never implies mastery.
4. **Security:** scan dependencies and secrets in CI; test cross-user access denial, input and upload limits, URL validation, rate limits, token redaction, and deletion/export behavior. Threat-model OAuth, evidence storage, model requests, and tool calls before release.
5. **Release:** require independent QA/Security review, no unresolved critical/high defects, operational runbook and rollback evidence, and human release approval.

## Product decisions to confirm during discovery

1. Confirm the personal-first initial user and whether the 10-hour weekly AI/delivery-leadership programme is an actual initial use case.
2. Approve or revise the proposed first-release scope and FR-001–FR-011, especially authenticated MCP, evidence files, AI assessment, and export/deletion.
3. Confirm whether initial use is single-user/personal and what future multi-user support must preserve.
4. Approve the data sent to an AI provider, source verification expectations, retention/deletion policy direction, and any hosting/data-residency constraints.
5. Confirm the first user journey and success measures before UX or application work begins.

## First implementation recommendation

After the Phase 0 gate, complete the approved UX foundation and Codespaces readiness as separate small changes. Then implement one traceable vertical slice from an approved journey, likely goal and milestone management (FR-001), only after its data ownership, API, and acceptance criteria are approved. Do not begin the slice until the PO approves the Phase 0 outputs and the relevant ADRs.

## Verification evidence

The archive contains no application source or test suite. The starter CI workflow only checks for `AGENTS.md`, `docs/PRODUCT/PRODUCT_CONSTITUTION.md`, and `docs/ADLC/IMPLEMENTATION_PLAN.md`. Local validation results are recorded in the handoff response; Codespaces execution remains unverified.
