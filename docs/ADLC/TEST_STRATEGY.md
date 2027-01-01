# Product Test and Security Strategy

**Status:** Proposed quality plan for the first product release. Exact performance, cost, and AI-quality thresholds require Product Owner approval and baseline evidence.

## Quality gates by layer

1. **Static and build checks:** formatter, lint, strict TypeScript/Python type checks, dependency policy, and reproducible locked installs.
2. **Unit tests:** domain rules for goal/track/stage state, progress derivation, artifact revisions, assessment state, memory lifecycle, and idempotency.
3. **API/database integration:** migrations from an empty database, persistence across restart, transaction behavior, input validation, authorization denial, export/deletion, and backup restore.
4. **Browser journeys:** learner signs in, resumes the case, saves/revises an artifact, receives feedback, returns after restart, sees truthful progress, exports work, and encounters accessible loading/empty/error states.
5. **Accessibility:** automated checks plus keyboard and screen-reader review of the dashboard, scenario artifacts, coach, and error/recovery states. Target WCAG 2.2 AA.
6. **AI evaluation:** fixed, versioned cases for source support, unsupported/ambiguous/stale content, risk escalation, prompt injection, tool permissions, uncertainty, refusal, provider timeout/rate-limit, and regression against approved examples.
7. **Operational readiness:** restore drill, alert test, rate/cost-limit test, provider outage exercise, incident/rollback walkthrough, and review of data retention/deletion evidence.

## Security test focus

- Authentication and server-side per-user authorization for every API and MCP operation; test cross-user read/write denial, anonymous denial, and owner-identifier tampering denial.
- Session/token lifecycle, logout/revocation, CSRF protections where cookie sessions are used, and security of authentication callbacks.
- Prompt injection in curriculum/help content and learner artifacts; prove retrieved text cannot override application policies or grant tools.
- Input/payload and upload limits, source URL validation including SSRF protections, safe rendering, encryption, and private object access controls.
- Provider credential isolation, prompt/data minimization, log redaction, rate limits, quotas, and audit integrity.
- User export/deletion across structured history, artifacts, derived memory, caches, and backups according to an approved retention policy; validate backup retention and recovery-point/recovery-time objectives.
- Secret scanning, dependency vulnerability scanning, and static security analysis in CI; define rotation and managed workload identity before deployment.
- Authorization and state-change checks for skills/agents; agents cannot directly run arbitrary SQL, shell, or unrestricted network actions.

## Evaluation policy

- Keep scenario facts and approved source material versioned and reviewable.
- Have humans establish ground truth and rubric criteria; do not let the model be its own only evaluator.
- Separate AI suggestion quality from learner progress and verified competence.
- Assert that no formal score, pass, or mastery label is available until an approved rubric version and threshold are configured; formative observations remain clearly labeled.
- Verify that a learner can acknowledge useful formative feedback without being forced to alter a correct artifact, and that enabling a later rubric preserves older formative attempts without silently rescoring them.
- Report exact model/provider, prompt/skill version, test set, command, and pass/fail evidence; avoid unsupported aggregate scores.
- Set numerical acceptance thresholds after representative baselines, reviewer agreement, and risk tolerance are known.

## Release gate

No production release until all approved acceptance criteria pass, independent QA and in-scope Security reviews have no unresolved critical/high findings, restore and rollback are demonstrated, cost/privacy boundaries are approved, and the Product Owner authorizes release.

