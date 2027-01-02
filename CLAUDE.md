# Claude Code entry point

This repository uses one shared governance contract for **Antigravity**, **Codex**, and **Claude Code**. Do not maintain duplicate or divergent rules here.

Read these files first before making changes:
- `AGENTS.md` (operating contract, roles, non-negotiables, Definition of Done, and multi-agent compatibility table)
- `WORKFLOW.md` (GitHub Issues task queue, dispatch gates, draft PR handoff, and remote/headless security boundaries)
- `docs/PRODUCT/PRODUCT_CONSTITUTION.md`
- `docs/PRODUCT/PRODUCT_DECISIONS.md`
- `docs/PRODUCT/REQUIREMENTS_BASELINE.md`
- `docs/ARCHITECTURE/SYSTEM_OVERVIEW.md`
- `docs/ADLC/IMPLEMENTATION_PLAN.md`
- `docs/SECURITY/SECURITY_BASELINE.md`

## Claude Code execution reminders
- Treat GitHub Issues as the authoritative task state; work only on complete, unblocked issues explicitly labeled `agent-ready`.
- Work in a dedicated branch or isolated worktree, stay strictly within assigned file ownership, and never edit the same files concurrently with another agent.
- Never commit secrets, print tokens, or request interactive browser OAuth inside headless remote hosts or Codespaces terminals; use environment/plugin/CLI credentials only.
- Run the planned verification commands, obtain independent QA (and Security review when auth, user data, AI/MCP, uploads, or secrets are touched), and open a **draft PR** with the direct GitHub URL. Never mark ready, merge, or deploy autonomously.
