# AI Growth OS

Self-directed professional learning workspace for Product Managers and programme managers building AI products (`PD-001`–`PD-006`). No product application runtime (`apps/web/`, `services/api/`), production hosting, or live cloud integration is implemented yet.

## Current repository status
- **Governed AI ADLC dispatcher (`tools/dispatcher/`):** Complete on `main` (Epic `#16`, closed; 74/74 unit tests in CI). Supports multi-agent workflows across **Antigravity**, **Codex**, and **Claude Code** from GitHub Codespaces or remote GitHub. Deferred live-CLI / Windows / Codespaces port `3000` checks are tracked in `#36`.
- **Product & architecture baseline (Track B, `#37`):** Phase 0 foundation. Canonical requirements are `FR-001`–`FR-017` in `docs/PRODUCT/REQUIREMENTS_BASELINE.md` v0.2 and approved decisions `PD-001`–`PD-006` in `docs/PRODUCT/PRODUCT_DECISIONS.md`.
- **Platform direction (`ADR-0007`):** **Codespaces + local PostgreSQL (synthetic data only)** for development/preview; **Google Cloud Run + Cloud SQL for PostgreSQL** as the durable production candidate. **No cloud resources or billing are authorized yet.**

## Product outcomes
- Guide PMs/programme managers through an end-to-end AI feature lifecycle (opportunity selection → risk/guardrails → evaluation → launch → post-launch monitoring) via a customer-support copilot case study (`PD-002`–`PD-004`).
- Support multi-learner self-service accounts with email verification and private workspaces (`PD-005`–`PD-006`). Organization/team tenancy is out of scope for v1.
- Preserve source provenance, artifact revisions, authorship, and evidence-backed progress without fabricating mastery claims.
- Apply governed AI ADLC: approved GitHub Issue plan (`agent-ready`) → isolated branch → tests + independent QA/Security review → draft PR → human merge.

## Leading stack proposal
Next.js/React/TypeScript; FastAPI/Python; PostgreSQL; server-side model-provider adapter; optional authenticated MCP (scope open in `#39`); Playwright/Pytest; GitHub Actions.

## Start here
1. Read `AGENTS.md`, `WORKFLOW.md`, and `docs/PRODUCT/PRODUCT_DECISIONS.md`.
2. Check open GitHub Issues (`#37` Track B epic, `#39` `EP-01` remaining PO decisions, `#40` `EP-02` foundation contract) before proposing changes.
3. Run dispatcher checks: `python3 -m unittest discover -s tests/dispatcher -v` (or `make test`).
4. Do **not** implement product code without an approved plan in a GitHub Issue labeled `agent-ready`.
