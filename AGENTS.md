# Agent Operating Contract

Read the product and architecture documents before changing code. Source of truth: approved requirements > ADRs/security/contracts > UX specification > sprint tasks > implementation > agent suggestions. Raise conflicts; never silently resolve them.

## Multi-agent and remote GitHub compatibility

All coding agents share this single contract and GitHub Issues task queue (`WORKFLOW.md`) across local workstations, GitHub Codespaces, and headless remote environments:

| Agent | Auto-loaded entry file | Codespaces / remote GitHub usage | Shared invariants |
|---|---|---|---|
| **Antigravity** | `AGENTS.md` | Connected GitHub plugin / `gh` CLI; no browser OAuth in headless remote sessions | `agent-ready` gate, isolated branch/worktree, QA/Security review, draft PR handoff, human merge |
| **Codex** | `AGENTS.md` + `CODEX.md` | `gh` CLI + Codespaces or local workspace; sandboxed `workspace-write` runner | Same as above |
| **Claude Code** | `CLAUDE.md` → `AGENTS.md` | `gh` CLI + Codespaces or local workspace; non-interactive env/CLI auth | Same as above |

Never maintain divergent rules in tool-specific entry files; link back here and to `WORKFLOW.md`.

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
