# Initial Release Backlog — planning proposal

This is a dependency-ordered product backlog, not an approved delivery schedule. Do not assign dates or story points before capacity is known. Each issue must cite FR IDs, file ownership, dependency state, exact verification commands, security scope, and user-visible acceptance criteria.

**Readiness rule:** keep identity/API, deletion/export, AI provider, assessment scoring, and MCP issues blocked until their listed Product Owner decisions are approved. A dependency row is not permission to implement a still-open product or architecture choice.

| Priority | Epic / outcome | Dependencies | Acceptance criteria |
|---|---|---|---|
| P0 | EP-01 Product and data decisions | None | Record transcript policy, cloud/billing boundary, case-source policy, and first-release MCP scope; update requirements and relevant ADR proposals. Multi-learner private workspaces (PD-005) and self-service sign-up (PD-006) are approved. |
| P0 | EP-02 Product foundation contract | EP-01 | Approve domain model, API conventions, migrations, auth boundary, error/idempotency behavior, data classification, privacy lifecycle, cost controls, and success evidence before code work is `agent-ready`. |
| P1 | EP-03 Durable learner workspace and identity | EP-01, EP-02, approved identity provider and hosting ADR | Learners self-register without invitations, verify their email before private workspace access, authenticate independently, recover and revoke sessions safely, and cannot read/write another learner's data; registration abuse controls, anonymous denial, owner-tampering denial, persistence, migration, and backup/restore behavior pass approved tests. |
| P1 | EP-04 Responsive product shell and dashboard | EP-02, EP-03 | Dashboard derives goal, stage, next action, saved work, blockers, and progress from API data; loading/empty/error/permission/retry states work; keyboard and screen-reader acceptance passes. |
| P1 | EP-05 Curriculum and case content | EP-02 | Approved case and lesson records are versioned; source owner, provenance, freshness, and verification state are visible; content changes do not silently rewrite learner evidence. |
| P1 | EP-06 Scenario workspace and artifacts | EP-03, EP-04, EP-05 | Learner enters/resumes all approved stages, saves drafts, revises, sees save state, and can distinguish learner writing from AI suggestions; reload/sign-in preserves work. |
| P1 | EP-07 Learning history, evidence, and export | EP-03, EP-06 | Sessions, artifacts, reviews, and assessments form a queryable history; memory is visible and correctable; export and deletion behavior meets approved policy. |
| P2 | EP-08 AI provider boundary and bounded skills | EP-02, EP-03, EP-05, EP-06 | API keeps provider keys server-side; versioned coach skills have typed inputs/outputs and scoped tools; quotas, cost accounting, uncertainty, timeout, rate-limit, and provider-outage behaviors pass tests. |
| P2 | EP-09 Evaluation and assessment | EP-05, EP-06, EP-08 | Rubric is Product Owner-approved; evaluation set covers ordinary, ambiguous, unanswerable, stale-source, high-risk, and prompt-injection cases; each feedback claim maps to evidence; no fabricated score is possible. |
| P2 | EP-10 Governed product agents and weekly review | EP-07, EP-08, EP-09 | PM coach, risk reviewer, evaluation coach, and launch/ops reviewer have distinct contracts and least-privilege context; weekly review is record-derived; no agent silently changes goals or claims verified skill. |
| P3 | EP-11 MCP/ChatGPT experience | EP-08, EP-10, explicit release-scope decision | MCP tools reuse identity/authorization and consent; unauthorized, malformed, duplicate, and unavailable-tool cases are tested; scope is approved before implementation. |
| P3 | EP-12 Production readiness | EP-03 through EP-11 | Restore drill, security review, accessibility review, AI evaluation, monitoring/alerts, spend controls, runbook, incident response, rollback, and release approval pass defined evidence gates. |

## Delivery gates

- Start one implementation task at a time from a complete `agent-ready` issue; independent QA and Security reviews inspect frozen changes.
- Build complete slices with real persistence and APIs; local mock data is allowed only in isolated tests and cannot be represented as saved product state.
- Do not treat Codespaces storage as the permanent learner-data service.
- Do not create cloud resources, enable billing, deploy production, or select a provider without the applicable Product Owner approval.
- RAG/vector storage and a general agent framework stay out of the baseline unless an approved requirement and evaluation show they are needed.
- Formal scoring/assessment stays blocked until the rubric and any pass threshold are approved.

