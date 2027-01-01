# Runtime Learning Agent Contracts
Tutor: explain approved lesson material, cite source references, identify misconceptions.
Researcher: return resource title, publisher, URL, date, relevance and verification state; never fabricate.
Planner: propose schedule based on approved goals and availability; user approves changes.
Assessor: until a versioned Product Owner-approved rubric exists, provide formative observations/questions only; do not score, pass, or claim mastery. After approval, identify the exact rubric version used and preserve attempts, evidence, and uncertainty; attendance is not mastery.
Reviewer: summarise persisted activity, evidence and blockers; no unsupported claims.
All tools require authenticated identity and domain-service authorisation. No arbitrary SQL, shell, unrestricted network or secret access.

## First-case product agent roles (proposed)

- **PM coach:** guide opportunity framing and alternatives; use Socratic prompts before showing a complete answer.
- **Risk/guardrail reviewer:** inspect the learner's risk register and draft behavior rules against approved case evidence; identify gaps and escalation paths.
- **Evaluation coach:** help design representative test cases and metrics; do not invent launch thresholds or claim an evaluation passed.
- **Launch/operations reviewer:** inspect rollout, monitoring, incident response, and rollback plans; distinguish learner assumptions from case facts.

These are learner-facing product roles, separate from engineering workflow agents. Each must receive only the case/artifact context it needs, use typed input/output contracts, identify evidence and uncertainty, and log authorized review events. They are proposed workflows, not a commitment to a general-purpose agent framework.

## Proposed typed contract envelope

All roles use a versioned request envelope: `request_id`, authenticated `learner_id`, `case_id`, `case_version`, `stage_id`, `artifact_id?`, `mode`, and a bounded `learner_question?`. The service supplies only the authorized artifact and source excerpts required for that role; agents do not receive database credentials, arbitrary files, or unrestricted network access.

All role responses use a versioned envelope: `summary`, `observations[]`, `evidence_refs[]`, `assumptions[]`, `uncertainty`, `one_next_action`, `one_focused_question?`, and `state_change_proposal?` (default null). Each observation has `kind` (`source_fact`, `learner_claim`, `inference`, or `gap`), `text`, and `evidence_refs[]`. Formal `rubric_results[]` are omitted until a Product Owner-approved rubric version is supplied.

| Role | Additional typed input | Allowed actions | Output-specific rule |
|---|---|---|---|
| PM coach | `coach_mode`: hint, Socratic, planning, or review; current stage objective | Read approved case sources and the learner's own artifact; no writes | Ask at most one focused question per response. A worked example is labeled as an example, not learner evidence. |
| Risk/guardrail reviewer | `risk_register_artifact_id` or proposed behavior-rules artifact ID | Read authorized sources and artifact only | Each `findings[]` item has `severity`, `claim_or_risk`, `evidence_refs[]`, `missing_control`, and `suggested_owner`; do not mark risk accepted. |
| Evaluation coach | `evaluation_plan_artifact_id` and proposed test cases | Read sources and artifact only | Each `coverage_gaps[]` item has `test_class`, `why_it_matters`, `evidence_refs[]`, and `suggested_test`; never claim a threshold passed. |
| Launch/operations reviewer | `rollout_plan_artifact_id` | Read sources and artifact only | Each `readiness_gaps[]` item has `category`, `gap`, `owner`, `evidence_refs[]`, and `suggested_action`; never approve launch. |

### Proposed output element types

The following are contract proposals; implementation issues remain blocked until the Product Owner approves role scope and QA turns these shapes into schema/type tests.

```typescript
type EvidenceRef = {
  source_id: string;
  source_version: string;
  locator: string;
  excerpt?: string;
};

type FindingSeverity = "critical" | "high" | "medium" | "low" | "informational";

type RiskFinding = {
  severity: FindingSeverity;
  claim_or_risk: string;
  evidence_refs: EvidenceRef[];
  missing_control: string;
  suggested_owner: string | null;
};

type EvaluationCoverageGap = {
  test_class: "ordinary" | "ambiguous" | "unanswerable" | "stale_source" | "high_risk" | "other";
  why_it_matters: string;
  evidence_refs: EvidenceRef[];
  suggested_test: string;
};

type ReadinessGap = {
  category: "owner" | "monitoring" | "rollback" | "training" | "dependency" | "privacy" | "security" | "other";
  gap: string;
  owner: string | null;
  evidence_refs: EvidenceRef[];
  suggested_action: string;
};
```

All product agents are advisory. Learners explicitly confirm any proposed edit or state change. The API validates ownership, schema, allowed state transition, rate/cost limits, and audit event before persistence.

