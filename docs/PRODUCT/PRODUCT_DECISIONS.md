# Product Decisions

This log records Product Owner-approved product choices. Material technical architecture choices belong in ADRs.

## PD-001: First-release audience

- **Status:** Approved
- **Decision:** Design the first complete learning journey for Product Managers and programme managers who are building AI products.
- **Rationale:** The Product Owner confirmed the recommended launch audience, which is closest to the stated need for realistic problems in AI-based product development.
- **Implications:** Initial scenarios and success measures center on PM/programme work in AI product development. AI career transition, AI leadership, and AI transformation remain broader audiences; their first-release journeys are not defined by this decision.
- **Source:** Product Owner confirmation in the product discovery conversation.

## PD-002: First end-to-end learning journey

- **Status:** Approved
- **Decision:** The first journey guides a PM through taking an AI feature from opportunity selection through risk and guardrails, evaluation, launch, and post-launch monitoring.
- **Rationale:** The Product Owner approved the recommended end-to-end scenario as the first practical learning journey for the selected audience.
- **Implications:** The course scenario should cover product decisions across the AI feature lifecycle and produce realistic work artifacts and observable evidence. Detailed scenario facts, lesson sequence, and assessment rubric remain to be designed.
- **Source:** Product Owner confirmation in the product discovery conversation.

## PD-003: First case study

- **Status:** Approved
- **Decision:** Use a customer-support copilot that drafts suggested replies from approved help content. A support agent reviews each draft and decides whether to edit, accept, or reject it before sending.
- **Rationale:** The Product Owner approved this recommended case as a concrete way to practice real PM decisions across the AI feature lifecycle.
- **Implications:** Learners must reason about source grounding, risk and guardrails, evaluation, launch, and monitoring. The case does not prescribe the product's model or retrieval architecture. Scenario facts and assessment criteria still need detailed design.
- **Source:** Product Owner confirmation in the product discovery conversation.

## PD-004: Case-study outcome balance

- **Status:** Approved
- **Decision:** The case-study product should help agents draft replies faster while maintaining answer correctness and human agent review.
- **Rationale:** The Product Owner approved this balance as the outcome for the first case.
- **Implications:** Measure workflow speed alongside answer quality and review behavior. Set numeric targets only after obtaining a baseline and agreeing risk tolerance.
- **Source:** Product Owner confirmation in the product discovery conversation.

## PD-005: First-release account and workspace model

- **Status:** Approved
- **Decision:** The first real release supports multiple separately authenticated learners, each with a private workspace. A learner cannot read or change another learner's records. Organization/team tenancy is not included by this decision.
- **Rationale:** The product is intended for PMs and programme managers as learners, so the first release needs to support distinct people and protect each person's learning history and work.
- **Implications:** Authentication, session lifecycle, tenant ownership, server-side authorization, and cross-account isolation must be designed before implementation. All private records and API operations are scoped to an authenticated learner. Codespaces may use synthetic development identities only; it is not production authentication.
- **Source:** Product Owner confirmation in the product planning conversation.

## PD-006: Learner account access

- **Status:** Approved
- **Decision:** Learners may create their own first-release account and private workspace without an invitation. Require email verification before access to private learning records and protect registration with proportionate abuse controls. Organization/team workspaces are not included.
- **Rationale:** The product is self-directed and should let an individual learner begin without a manual invitation step.
- **Implications:** Registration, verification, recovery, session revocation, rate limiting/abuse controls, and privacy-safe account lifecycle behavior are part of the identity slice. Authentication provider and sign-in method remain open technical decisions.
- **Source:** Product Owner confirmation in the product planning conversation.

