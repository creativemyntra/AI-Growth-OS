# Case Study 1: Customer-Support AI Copilot

## Status and use

Approved as the first learning case study. This is a learning simulation, not a production feature specification. The organization and circumstances below are illustrative. No real customer data, performance baseline, financial result, or acceptable error threshold has been supplied or should be assumed.

## Scenario

You are a Product Manager or programme manager leading a cross-functional effort for a software product with a customer-support team. Support agents answer recurring product questions using approved help-center content. A stakeholder proposes an AI copilot that drafts a suggested reply from that content. The agent remains responsible for checking, editing, accepting, or rejecting each draft before sending it. PM learners lead product choices; programme-manager learners coordinate dependencies, governance cadence, readiness, owners, and escalations across the same lifecycle.

The product problem is not yet proven. As the PM, establish whether this is the right problem and whether an AI feature is appropriate. Then take the proposal through risk, evaluation, launch, and post-launch monitoring.

## Learner outcome

Produce an evidence-based product decision and a reviewable plan for a safe, useful AI support-drafting capability. The learner must show what evidence is missing, who should supply it, which risks require controls, how quality will be evaluated, and what the team will do when results are unacceptable.

The Product Owner-approved outcome is to help agents draft replies faster while maintaining answer correctness and agent review. No numeric target is currently approved. The learner must propose how to establish the baseline and justify a threshold from product evidence and risk tolerance.

## Practice sequence and work artifacts

Every stage follows a self-learning loop: concept and context, a worked example, learner attempt, formative feedback, revision when requested (or acknowledgment when no change is needed), and reflection/transfer. Until a rubric is approved, do not score, pass, or claim mastery.

### 1. Frame the opportunity

- Identify the user and support workflow, pain point, and affected customers.
- Request evidence that the pain is frequent and meaningful; distinguish stakeholder opinion from measured facts.
- Define the intended outcome and baseline measures to collect.
- Compare an AI copilot with process, content, search, or conventional automation improvements.

**Artifact:** opportunity brief with user, problem evidence, alternatives, assumptions, and proposed outcome measures.

Programme-manager evidence: dependency map across product, engineering, support, security/privacy, and content owners; decision cadence and escalation owner.

### 2. Map data and product boundaries

- Inventory approved help content and identify its owners, freshness, gaps, and access rules.
- Identify whether customer-specific or sensitive information may enter prompts or drafts.
- Decide what the copilot may answer, what it must refuse or qualify, and when it must escalate.
- Decide how an answer should be grounded in approved content; evaluate retrieval as an option rather than an automatic requirement.

**Artifact:** source and data-flow map with unresolved ownership, privacy, and content-quality questions.

### 3. Define risks and guardrails

- Consider unsupported claims, stale instructions, incorrect account-specific advice, prompt injection in content, inappropriate disclosure, and automation bias.
- Preserve an agent review step before any customer-facing send.
- Define safe fallback and escalation behavior when evidence is missing, sources conflict, or the request is outside scope.
- Assign an owner and response for each material risk.

**Artifact:** risk register and behavior/guardrail specification.

### 4. Plan evaluation

- Create a representative test set from approved examples, including ordinary, ambiguous, unanswerable, outdated-content, and high-risk requests.
- Define how reviewers judge factual support, source correctness, completeness, tone, escalation, and harmful or private output.
- Measure agent edits, acceptance and rejection alongside quality, workflow impact, latency, and cost.
- Set launch thresholds only after the product team understands the baseline, risk tolerance, and reviewer agreement.

**Artifact:** evaluation plan with test-set ownership, review method, metrics, thresholds to be agreed, and failure actions.

### 5. Plan launch and operations

- Propose a controlled rollout with named users, training, support ownership, and a way to disable the feature.
- Decide which events and quality signals are logged, with privacy-conscious retention.
- Define monitoring for source changes, unsupported-answer reports, agent behavior, cost, and service reliability.
- Specify who investigates an incident, how the feature is paused or rolled back, and how affected content or users are handled.

**Artifact:** rollout, monitoring, incident-response, and rollback plan.

Programme-manager evidence: cross-team readiness checklist, dependency status, decision forum/cadence, accountable operational owners, and escalation path.

### 6. Review post-launch evidence and decide

- Review an authored, explicitly fictional telemetry and incident packet; distinguish the supplied evidence from assumptions.
- Decide whether to continue, mitigate, pause, or roll back the feature, and explain what evidence supports the decision.
- Identify follow-up owners, customer/support communication, and the next evaluation or monitoring step.
- No numeric telemetry, customer outcome, or threshold is valid until the curriculum team authors and labels it as fictional scenario evidence.

**Artifact:** post-launch decision record with evidence references, action, owners, and follow-up criteria.

Programme-manager evidence: cross-team impact, governance escalation, operational handoff, and accountable action tracking.

## Assessment dimensions

Review the learner's evidence for:

1. Problem framing and consideration of non-AI alternatives.
2. Clear boundaries between approved evidence, model output, and human judgment.
3. Risk coverage and actionable ownership of safeguards.
4. Evaluation that tests failure cases as well as normal examples.
5. Measurable value, operational readiness, and credible rollback decisions.

The rubric and pass thresholds remain to be designed. The learning product must not award a capability claim based only on completion or AI-generated self-report.

## Open scenario design work

- Choose an illustrative product and support workflow without implying real customer evidence.
- Author the help-content sample set and ground-truth expected answers.
- Define scenario branches where new evidence changes the PM's recommendation.
- Create facilitator/agent guidance, learner templates, scoring rubric, and accessibility review.
- Decide which learning records and work artifacts the application will persist.

