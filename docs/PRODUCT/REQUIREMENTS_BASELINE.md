# Requirements Baseline v0.1 — proposed for approval
| ID | Requirement | Acceptance evidence |
|---|---|---|
| FR-001 | Manage goals and milestones | CRUD and milestone history persist |
| FR-002 | Organise tracks/modules/lessons | Track-to-lesson hierarchy visible |
| FR-003 | Attach learning resources | Metadata, source URL and verification state saved |
| FR-004 | Track sessions | Start/complete, duration, notes and status persist |
| FR-005 | Record evidence | URL/file reference linked to lesson and goal |
| FR-006 | Assess knowledge | Rubric feedback and attempt history persist |
| FR-007 | Calculate progress | Separate activity, knowledge, capability and outcome measures |
| FR-008 | AI learning coach | Teach, plan, retrieve, assess and recommend via scoped tools |
| FR-009 | Weekly review | Summary derived from persisted records |
| FR-010 | ChatGPT integration | Authenticated MCP operations for authorised learner |
| FR-011 | Data export/deletion | Export and deletion workflow available |

## NFR
Security: server-side authz, secret protection. Privacy: minimised data and retention policy. Accessibility: WCAG 2.2 AA target. Reliability: idempotent writes and recovery. Performance: define budgets before release. Observability: structured logs and audit. AI quality: evaluate grounding, source quality, tool correctness and uncertainty.
