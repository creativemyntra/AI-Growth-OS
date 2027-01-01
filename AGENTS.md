# Codex / Agent Operating Contract

Read the product and architecture documents before changing code. Source of truth: approved requirements > ADRs/security/contracts > UX specification > sprint tasks > implementation > agent suggestions. Raise conflicts; never silently resolve them.

## Workflow per task
1. Inspect repository and relevant docs.
2. State objective, requirement IDs, assumptions and likely files.
3. Make the smallest coherent change.
4. Add/update tests.
5. Run checks and report exact commands/results.
6. Review security, accessibility, failure states and regression impact.
7. Report changed files, evidence, limitations and follow-ups.

## Agent roles
Product; UX; Architecture; Frontend; Backend; AI/MCP; Curriculum Research; QA; Security; Release. Orchestrator sequences work. No two agents edit the same files concurrently. QA and Security independently review implementation. Agents cannot approve their own work.

## Non-negotiables
- TypeScript strict mode; typed Python.
- Validate external inputs and enforce server-side authorisation.
- Never commit secrets or log tokens.
- Use migrations and idempotency for retried writes.
- Audit goal, evidence, assessment and AI tool actions.
- Distinguish planned, started, completed, assessed and verified.
- Never fabricate sources, scores or progress.
- AI recommendations are suggestions; user approves consequential changes.
- No microservices, Kubernetes, vector DB or agent framework without an approved ADR.
- No production deployment without human approval.

## Definition of Done
Acceptance criteria met; tests pass; positive/negative/edge cases considered; UI accessibility/responsiveness checked; security/privacy reviewed; docs updated; no unresolved critical/high defect; evidence reported honestly.
