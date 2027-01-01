# AI Growth OS — Product Brief

**Status:** Planning proposal. Product decisions PD-001–PD-006 are approved; cloud platform, identity provider, cost limits, detailed curriculum, and release acceptance remain open.

## Product purpose

AI Growth OS is a self-directed professional learning product that helps Product Managers and programme managers make sound decisions while building AI products. It teaches through realistic, multi-stage work rather than passive lessons alone. The learner produces artifacts, receives evidence-based feedback, revises work when needed, and builds a traceable record of capability.

## First audience and case

The first-release audience is PMs and programme managers building AI products (PD-001). The first journey follows an AI feature from opportunity selection through risk and guardrails, evaluation, launch, and post-launch monitoring (PD-002). Its first case is a customer-support copilot that drafts suggested replies from approved help content while a support agent reviews every draft before send (PD-003).

The case-study goal is faster reply drafting while maintaining answer correctness and human review (PD-004). Numeric targets require baseline data and an explicit risk decision. The case is a fictional learning simulation, not an app feature specification or a claim about measured customer results.

## Learner experience

1. The dashboard shows the learner's current goal, case stage, saved artifacts, evidence-backed progress, blockers, and a clear next action.
2. Each stage provides concept/context, a worked example, a realistic PM/programme task, and an expected artifact; the learner attempts it, receives feedback, revises when requested or acknowledges feedback when no change is needed, then reflects and transfers the idea to another situation.
3. The learner drafts and may revise work. The product preserves authorship, revision history, source provenance, and the difference between learner content and AI suggestions.
4. Until a Product Owner-approved rubric exists, feedback is formative observations and questions only; there is no formal score, pass, or mastery claim. Later, assessment may map feedback to an approved rubric and case evidence. Feedback identifies missing evidence and uncertainty and offers a concrete next action; the learner may acknowledge feedback and continue when no revision is needed.
5. A weekly review summarizes persisted activity and evidence. The learner can inspect, correct, and delete visible memory and export their records.

## Product capabilities

- Self-service learner registration with email verification and proportionate abuse controls, plus separately authenticated private workspaces, goals, learning tracks, lessons, sessions, artifacts, assessments, and learning history (PD-005, PD-006). Organization/team tenancy is not included.
- A real API and database behind the web experience; dashboard and product records are backed by persisted state.
- Versioned curriculum and source-aware materials.
- Versioned learning skills and bounded product agents for coaching, risk review, evaluation, and launch planning. They identify evidence and uncertainty; they do not silently change goals or claim verified capability.
- A provider boundary for AI calls, with server-side credentials, usage accounting, cost/rate limits, and failure behavior.
- Export, deletion, authorization, accessibility, monitoring, backup/restore, and operational runbooks required for a production release.

## Boundaries

- Codespaces is the current development and preview environment. It is not the durable production home for learner data.
- The cloud provider, production hosting, authentication provider, spend ceiling, and any billing account need explicit Product Owner approval.
- RAG, a vector database, a general agent framework, and provider-specific free tiers are not defaults. Add them only for a validated requirement and record the trade-off.
- Wider audiences—AI career transitioners, AI leaders, and transformation practitioners—remain in the product vision; their first-release journeys are undefined.
- Marketplace, social feed, payments, certificates, autonomous goal changes, autonomous deployment, and native mobile apps remain out of scope initially.

## Release quality

The product may be built in small slices, but each shipped slice must complete a real learner outcome. Before production release, identity and data isolation, save/resume, export/deletion, AI failure handling, accessibility, backup/restore, monitoring, cost controls, and rollback must be tested against approved criteria. No dates or numeric success thresholds are invented in this brief.

