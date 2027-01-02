# AI Growth OS — Governed AI ADLC Agent Execution Backlog v1.0

**Status:** Ready for Phase 0 execution planning; product-owner approval required before feature coding.  
**Repository:** creativemyntra/AI-Growth-OS  
**Working branch:** feat/ai-growth-os-learning-platform-baseline

## 1. Governance model
One orchestrator coordinates specialist agents. Agents are task-scoped contributors, not independent authorities. The orchestrator maintains dependencies, file ownership, requirement traceability and evidence. Human product owner approves product scope, UX baseline, architecture decisions and production releases.

### Agent roles
- ORCH — ADLC Orchestrator: sequencing, dependency management, file ownership, gate reporting.
- PROD — Product Agent: PRD, requirements, user journeys, acceptance criteria and prioritisation.
- UX — UX Agent: information architecture, design system, high-fidelity screen specs and accessibility.
- ARCH — Architecture Agent: system boundaries, data model, API contracts, ADRs and NFRs.
- FE — Frontend Agent: Next.js application and interaction implementation.
- BE — Backend Agent: FastAPI, domain services, persistence, migrations and API security.
- AI — AI/MCP Agent: coach workflows, Responses API adapter, MCP tools and evaluation hooks.
- CURR — Curriculum Research Agent: learning materials, source provenance, lesson plans and rubrics.
- QA — QA Agent: test strategy, test cases, automation and independent verification.
- SEC — Security Agent: threat model, access controls, privacy, dependency and secret reviews.
- REL — Release Agent: CI/CD, deployment, monitoring, backups, rollback and runbook.

## 2. Agent operating contract
Every task must include: task ID, requirement IDs, objective, assumptions, dependencies, allowed files, prohibited files, acceptance criteria, test expectations and evidence required.

Agent workflow:
1. Read AGENTS.md and relevant approved product/architecture/UX documents.
2. Inspect current repository state before changing files.
3. Report proposed file ownership and implementation plan.
4. Make the smallest coherent change.
5. Add or update tests and documentation.
6. Run checks and report exact commands and results.
7. Perform self-review for security, accessibility, errors and regression.
8. Submit evidence for independent QA/Security review.
9. Orchestrator updates traceability and gate status.

No two agents may edit the same file concurrently. Agents must not claim tests passed unless executed. Agents must not create fake screenshots, metrics, source citations or deployment status.

## 3. Phase 0 — Product foundation
### P0-01 Product baseline reconciliation
Owner: PROD; reviewer: ORCH  
Tasks: inspect existing repository docs, identify conflicts/duplicates, reconcile scope and write requirement register.  
Acceptance: every requirement has unique ID, priority, owner, acceptance criteria and traceability target.

### P0-02 User journey and domain validation
Owner: PROD; reviewer: UX  
Tasks: validate learner journeys, session states, resource lifecycle, evidence lifecycle and review cadence.  
Acceptance: primary journeys and state transitions documented; ambiguous policy decisions listed.

### P0-03 Architecture and data design
Owner: ARCH; reviewer: BE + SEC  
Tasks: domain model, API boundaries, auth approach, storage, AI service boundary and ADRs.  
Acceptance: approved diagrams, schema draft, API contract and open decisions.

### P0-04 Threat model and privacy
Owner: SEC; reviewer: ARCH  
Tasks: data classification, trust boundaries, MCP threats, prompt injection, secret handling, data export/deletion and abuse cases.  
Acceptance: threat register with mitigations and security acceptance tests.

### P0-05 UX direction and prototype plan
Owner: UX; reviewer: PROD  
Tasks: information architecture, design tokens, seven screen prototypes and state coverage.  
Acceptance: screen-by-screen specification and review checklist approved.

### P0-06 QA and measurement strategy
Owner: QA; reviewer: PROD + ARCH  
Tasks: test pyramid, KPI definitions, test data policy, AI evaluation plan and release gates.  
Acceptance: traceable test strategy and unambiguous metric formulas.

**Phase 0 exit:** product owner approves scope, UX direction, architecture decisions needed for implementation, threat model, measurement definitions and prioritised backlog.

## 4. Phase 1 — UX foundation
- P1-01 Design tokens and component inventory (UX/FE).
- P1-02 Responsive application shell and navigation (FE).
- P1-03 Today dashboard prototype and implementation (UX/FE).
- P1-04 Goal roadmap and learning path interactions (UX/FE).
- P1-05 Lesson reader and resource library interactions (UX/FE).
- P1-06 AI Coach and practice lab interface (UX/FE).
- P1-07 Accessibility and visual regression baseline (QA/UX).

Exit: approved visual baseline, functional navigation, responsive layouts, keyboard/accessibility checks and all major screen states.

## 5. Phase 2 — Learning domain
- P2-01 Identity and learner preferences (BE/SEC).
- P2-02 Goals, milestones and roadmap APIs (BE).
- P2-03 Tracks, modules and lessons APIs (BE).
- P2-04 Resource library, provenance and link status (BE/CURR).
- P2-05 Notes and reading progress (BE/FE).
- P2-06 Schedule and session lifecycle (BE/FE).
- P2-07 Evidence and portfolio (BE/FE).
- P2-08 Assessments and rubric versioning (BE/QA).
- P2-09 Dashboard metrics and progress formulas (BE/FE/QA).
- P2-10 End-to-end primary learner journey (QA).

Exit: migrations, API tests, positive/negative/edge tests and browser tests pass; data ownership and audit checks verified.

## 6. Phase 3 — AI learning coach
- P3-01 Provider adapter and model configuration (AI/ARCH).
- P3-02 Context retrieval and source-grounded answers (AI/CURR).
- P3-03 Tutor workflow and lesson scaffolding (AI).
- P3-04 Research workflow and source validation (AI/CURR).
- P3-05 Practice generation and rubric-based assessment (AI/QA).
- P3-06 Weekly review and schedule proposals (AI/PROD).
- P3-07 Tool permission, confirmation and audit framework (AI/SEC).
- P3-08 AI evaluation dataset and regression suite (QA/AI).

Exit: factuality, source-grounding, tool correctness, refusal/uncertainty, prompt injection and permission tests meet approved thresholds.

## 7. Phase 4 — ChatGPT / MCP integration
- P4-01 MCP server and authenticated connection (AI/BE/SEC).
- P4-02 Read tools: today plan, goals, lesson, resources, progress (AI).
- P4-03 Write tools: notes, session reflection, evidence, assessment (AI/BE).
- P4-04 Confirmation and idempotency for write operations (BE/SEC).
- P4-05 ChatGPT app UI and interaction states (FE/AI).
- P4-06 Cross-surface sync and end-to-end tests (QA).
- P4-07 Integration documentation and user setup guide (REL).

Exit: authorised user can complete a learning workflow from ChatGPT; data is consistent with web workspace; no unauthorised cross-user access.

## 8. Phase 5 — Release readiness
- P5-01 CI required checks and branch protection (REL).
- P5-02 Dependency, secret and container scans (SEC/REL).
- P5-03 Observability, alerts and error handling (REL/BE).
- P5-04 Backup, restore and deletion verification (REL/SEC).
- P5-05 Performance and accessibility validation (QA).
- P5-06 Deployment and rollback rehearsal (REL).
- P5-07 Release evidence pack and human approval (ORCH).

Exit: no unresolved critical/high defects, documented operational ownership, tested recovery, security approval and human release approval.

## 9. Definition of Done
A task is done only when acceptance criteria are met; code and docs are updated; relevant positive, negative, edge and NFR tests are considered; exact test commands/results are reported; no unresolved critical/high defect remains; security/accessibility impact is reviewed; traceability is updated; and independent review is complete where required.

## 10. Initial sprint sequencing
Sprint 0: repository reconciliation, requirements register, architecture/ADRs, threat model, UX screen specifications and QA strategy.  
Sprint 1: design system, app shell, dashboard and core domain schema/API skeleton after Gate 0.  
Sprint 2: goals, curriculum, resources, notes and session tracking.  
Sprint 3: evidence, assessments, progress reporting and end-to-end learner journey.  
Sprint 4: AI tutor/researcher/planner/assessor and evaluation suite.  
Sprint 5: MCP/ChatGPT integration, security hardening and release readiness.

Sprint lengths, capacity and delivery dates are not committed until repository inspection, estimates and dependencies are validated.

## 11. Required agent reports
Each agent returns:
- Task and requirement IDs.
- Files inspected and changed.
- Decisions and assumptions.
- Acceptance criteria status.
- Tests run with exact results.
- Security/accessibility/regression notes.
- Evidence links.
- Open risks and follow-up work.

## 12. Release rule
The orchestrator may report readiness but cannot authorise production release. Human approval is mandatory.
