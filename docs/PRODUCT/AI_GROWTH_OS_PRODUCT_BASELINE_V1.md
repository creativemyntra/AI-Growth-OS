# AI Growth OS — Product Baseline v1.0

> **Status: Superseded / historical planning baseline (reconciled 2027-01-02).**  
> This document contains starter-era assumptions that conflict with Product Owner-approved decisions in `docs/PRODUCT/PRODUCT_DECISIONS.md` (`PD-001`–`PD-006`) and `docs/PRODUCT/REQUIREMENTS_BASELINE.md` v0.2:
> - **Users/accounts:** Approved `PD-005` / `PD-006` require **multi-learner self-service accounts** with email verification and private workspaces (not single individual learner in v1).
> - **First journey:** Approved `PD-001`–`PD-004` center on **PMs/programme managers** and the **customer-support copilot** 6-stage case (not the fixed 10-hour/week `Asia/Kolkata` schedule below).
> - **MCP / ChatGPT:** Inclusion in v1 (`FR-017` in `REQUIREMENTS_BASELINE.md`) remains an open decision in `#39` (`EP-01`), not a settled v1 commitment.
> - **Requirement ID collision:** The `FR-001`–`FR-020` IDs in section 7 below **collide with and differ from** the canonical `FR-001`–`FR-017` IDs in `docs/PRODUCT/REQUIREMENTS_BASELINE.md`. Do **not** cite `FR-*` IDs from this file in new issues or PRs; use `docs/PRODUCT/REQUIREMENTS_BASELINE.md` as the source of truth.
>
> Preserved for historical reference only.

**Original metadata:** Proposed baseline for product-owner review  
**Product:** AI Growth OS — Personal AI Learning & Capability Platform  
**Primary user (superseded):** One individual learner in v1; multi-user expansion is a future option.  
**Timezone:** Asia/Kolkata (configurable)  
**Weekly learning commitment (superseded):** 10 hours

## 1. Product vision
Help a learner convert long-term goals into structured learning, deliberate practice, demonstrable capability and measurable outcomes. The product combines a premium web workspace with an AI learning coach accessible from ChatGPT through an authenticated MCP integration.

This is not a reminder app, course catalogue or generic chatbot. It is a goal-to-capability system.

## 2. Product outcomes
1. Every active goal has measurable outcomes, milestones and a review date.
2. Every scheduled learning session has a clear objective, material, exercise and expected evidence.
3. Learners can find where material lives and understand why it is relevant.
4. Learning activity, knowledge, demonstrated capability and goal achievement are measured separately.
5. The AI coach can teach, plan, research, assess and update learner records through authorised tools.
6. The web workspace and ChatGPT experience use the same source of truth.
7. All progress and AI-generated recommendations are explainable and auditable.

## 3. Initial learner goal profile
The initial curriculum is the 2027 AI Program & Delivery Leadership plan:
- Monday — AI Foundations (1 hour)
- Tuesday — AI Product Management & Strategy (1 hour)
- Wednesday — Architecture & Agents (1.5 hours)
- Thursday — Automation Development (1.5 hours)
- Friday — Leadership & Communication (1 hour)
- Saturday — Flagship Project Build (3 hours)
- Sunday — Weekly Review & Planning (1 hour)

Total: 10 hours per week. Missed sessions are rescheduled or consciously deferred; the system must not double the next session's workload automatically.

## 4. Personas and permissions
### Personal learner
Can manage goals, curriculum, schedule, notes, resources, evidence, assessments and personal settings.

### AI learning coach
Can read permitted learner context, retrieve approved material, generate lessons and exercises, evaluate work against rubrics, and propose changes. It must not silently mark a goal achieved, fabricate evidence, or make consequential changes without user confirmation.

### System administrator (future multi-user scope)
Not required for v1 beyond secure operational administration.

## 5. Product modules
1. **Home / Today:** next session, today's objective, quick resume, weekly allocation, blockers and recent achievements.
2. **Goals & Roadmap:** goals, outcomes, milestones, target dates, dependencies and review status.
3. **Learning Tracks:** tracks, modules, lessons, prerequisites and mastery criteria.
4. **Learning Library:** resources, notes, videos, official documentation, source metadata, tags, reading status and saved references.
5. **Session Tracker:** planned/started/completed/deferred status, actual duration, reflection and evidence.
6. **AI Coach:** tutoring, Socratic questioning, research, lesson planning, feedback and review.
7. **Practice & Project Lab:** assignments, project milestones, repository links, artefacts and demonstrations.
8. **Assessments:** knowledge checks, practical rubrics, attempts, feedback and skill evidence.
9. **Review Centre:** weekly, monthly and quarterly reviews with outcome comparisons.
10. **Settings & Integrations:** profile, timezone, schedule, ChatGPT connection, data export and deletion.

## 6. Core user journeys
### Journey A — Start today's learning
Open Today → view objective and duration → open linked lesson → study material → complete practical exercise → submit reflection/evidence → record session → see next recommended action.

### Journey B — Find learning material
Open a lesson → see a short learning brief → choose reading/video/reference → see source type, publisher, date and estimated effort → save notes → mark resource read. Missing or inaccessible resources must be clearly identified, never silently replaced by invented links.

### Journey C — Learn through ChatGPT
Ask the coach to teach today's topic → coach retrieves current goal and lesson context → explains with examples → asks a check-for-understanding question → offers practice → records outcome only after explicit learner confirmation.

### Journey D — Weekly review
Coach retrieves planned sessions and actual records → compares activity, knowledge checks and deliverables → identifies gaps and blockers → proposes next week's adjustments → learner approves changes.

## 7. Functional requirements
- FR-001: Create, edit, archive and review goals with measurable outcome definitions.
- FR-002: Create milestones with target dates, dependencies and evidence requirements.
- FR-003: Maintain learning tracks, modules, lessons, prerequisites and rubrics.
- FR-004: Attach multiple resources to each lesson with title, type, URL or file reference, publisher, publication/updated date when known, source classification, access status and estimated duration.
- FR-005: Search and filter resources by topic, track, type, source and status.
- FR-006: Maintain learner notes and link notes to lessons and resources.
- FR-007: Schedule recurring sessions using learner timezone and configurable availability.
- FR-008: Record planned, started, completed, deferred and cancelled session states with actual duration.
- FR-009: Require explicit confirmation before a session is marked completed by an AI tool.
- FR-010: Record evidence as notes, URLs, repository references or uploaded artefacts with provenance.
- FR-011: Run knowledge checks and store attempts, answers, score and feedback.
- FR-012: Evaluate practical submissions against explicit rubrics and preserve evaluator feedback.
- FR-013: Display separate activity, knowledge, capability and outcome measures.
- FR-014: Provide AI tutor, planner, researcher, assessor and review workflows.
- FR-015: Expose scoped MCP tools for ChatGPT access to learner records and actions.
- FR-016: Enforce authentication, authorisation and audit logging for every write action.
- FR-017: Synchronise ChatGPT and web workspace through the same backend.
- FR-018: Export learner data and support account/data deletion workflows.
- FR-019: Show source provenance and freshness for retrieved learning material.
- FR-020: Support empty, loading, stale, partial, offline and error states.

## 8. Non-functional requirements
- NFR-001 Security: server-side authorisation on every protected operation; secrets never in browser code or repository.
- NFR-002 Privacy: collect only data needed for learning; provide export and deletion; no model-training use of learner content without explicit contractual permission.
- NFR-003 Reliability: idempotent writes, safe retries and visible failure states.
- NFR-004 Accessibility: target WCAG 2.2 AA; keyboard support, visible focus, semantic structure and contrast.
- NFR-005 Performance: define measurable budgets during architecture baseline; initial target p75 LCP <= 2.5s on representative broadband and API p95 <= 500ms for ordinary non-AI reads, subject to measurement.
- NFR-006 Observability: structured logs, request IDs, error monitoring and audit events without secrets or sensitive prompt dumps.
- NFR-007 Portability: reproducible local/Codespaces setup and environment-based configuration.
- NFR-008 Maintainability: modular monolith, typed API contracts, migrations and automated tests.
- NFR-009 AI quality: source-grounded answers, explicit uncertainty, tool permission checks and evaluation suite.
- NFR-010 Data integrity: distinguish planned, started, completed, assessed and verified states.

## 9. Measurement model
Do not collapse all progress into one opaque score.

- **Activity completion:** completed scheduled sessions / scheduled sessions, with cancelled sessions excluded by policy.
- **Time adherence:** actual learning minutes / planned learning minutes; display overrun separately rather than rewarding excessive time.
- **Knowledge evidence:** latest valid assessment result by topic, with attempt history.
- **Capability evidence:** rubric-based practical deliverables and reviewer status.
- **Goal achievement:** milestone evidence accepted / milestones due, with explicit human approval.
- **Material coverage:** active lessons with at least one verified, accessible resource / active lessons.

Formulas, exclusions and time windows must be documented in the UI and tests.

## 10. AI behaviour and boundaries
- Ground explanations in lesson material or cited authoritative sources when factual currency matters.
- Label generated study notes as AI-generated.
- Never invent a resource, citation, completion, assessment or achievement.
- Distinguish fact, recommendation, inference and uncertainty.
- Ask one focused question when essential learner context is missing.
- Tool actions must be scoped, authenticated, audited and confirmed where consequential.
- Never infer mastery solely from time spent or a self-reported confidence score.
- AI feedback is advisory; learner retains control of goals and schedule.

## 11. Out of scope for v1
- Public course marketplace and social learning network.
- Employer/team administration and cohort analytics.
- Paid course checkout or content licensing marketplace.
- Autonomous career decisions or credential claims.
- Autonomous changes to learner goals or schedule.
- Full offline-first synchronisation.
- Unbounded autonomous agents or multi-agent free-form code execution.

## 12. Release acceptance
V1 is acceptable only when the primary journey works end-to-end: create goal → view roadmap → open lesson and material → complete practice → save evidence → assess understanding → review progress → continue through ChatGPT and web workspace with consistent records. All critical security, data integrity, accessibility and regression tests must pass. Production release requires explicit human approval.
