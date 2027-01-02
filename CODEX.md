# Codex entry point
Read `AGENTS.md` and `WORKFLOW.md`, then:
- `docs/PRODUCT/PRODUCT_CONSTITUTION.md`
- `docs/PRODUCT/PRODUCT_DECISIONS.md`
- `docs/PRODUCT/REQUIREMENTS_BASELINE.md`
- `docs/ARCHITECTURE/SYSTEM_OVERVIEW.md`
- `docs/ADLC/IMPLEMENTATION_PLAN.md`
- `docs/SECURITY/SECURITY_BASELINE.md`

Start with repository inspection and the authoritative GitHub issue queue (`WORKFLOW.md`). Do not build the whole application in one pass. Propose a small task plan and wait for approval before broad implementation. Every task must cite requirement IDs, acceptance criteria, files, tests, security considerations and exact results. Never claim tests, integrations or deployments succeeded without evidence. In headless remote or Codespaces environments, use environment/plugin/CLI auth only—never print tokens or prompt for interactive browser OAuth.
