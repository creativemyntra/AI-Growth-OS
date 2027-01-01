# Proposed System Overview

**Status:** Candidate architecture for Product Owner review; no cloud host, billing plan, identity provider, or production data store is approved. The lead design keeps a relational canonical database and a modular service boundary. Decision context is in `docs/ADRs/0007-persistent-platform-and-hosting.md`.

- Next.js web: dashboard, curriculum, library, tracker, project lab, reviews.
- FastAPI modular monolith: identity, goals, curriculum, resources, sessions, assessments, evidence, analytics, audit.
- AI boundary: provider adapter, prompt/skill version registry and evaluations. OpenAI Responses API is the starter's leading candidate, not an approved lock-in.
- Optional MCP server: scoped ChatGPT tools calling the same domain services, deferred until first-release scope and authentication are approved.
- PostgreSQL: canonical records and audit history. Private object storage is only needed if an upload capability is approved; evidence can remain link/reference based until then.

Core entities: User, LearnerWorkspace, Goal, Milestone, LearningTrack, Module, Lesson, Resource, Session, Assessment, AssessmentAttempt, Evidence, Project, Recommendation, AuditEvent. Every learner-owned record has an authenticated owner boundary enforced by domain services and persistence queries; client-supplied owner identifiers never authorize access. Organization/team tenancy is out of scope for the first release.

States must distinguish planned/in-progress/completed; submitted/evaluated; unreviewed/verified/stale/unavailable resources. Attendance is not mastery.

AI may propose and explain. Domain services validate identity, permissions, inputs and state transitions. Private product APIs require authentication, and every learner-owned read/write is scoped to the authenticated learner, including nested artifacts and history. No arbitrary SQL or unrestricted shell/network tools. Use request IDs, idempotency, bounded retries and audit events.

## Development versus durable product data

Codespaces remains the app preview and development environment. A PostgreSQL service in the Codespace is suitable for local development and synthetic test data only. It is not the durable production store for learner history. A managed production database, backups, restoration, identity, cost controls, and deployment require a separate approved ADR and Product Owner release approval.

## AI memory and retrieval

Keep structured learning events, learner-authored artifacts, editable user-visible memory, optional conversation transcripts, and curriculum source material as distinct records. Start with ordinary search over versioned curriculum sources. Add vector retrieval only if evaluation shows it improves an approved user outcome and an ADR records data, cost, and quality trade-offs. The support-copilot case may teach learners to assess retrieval for their scenario; it does not mandate retrieval for AI Growth OS.

## Product skills and agents

Represent in-product skills as versioned workflows with bounded inputs, typed outputs, source/uncertainty conventions, and authorized actions. Candidate roles: PM coach, risk/guardrail reviewer, evaluation coach, and launch/operations reviewer. They share domain services and authorization checks; a general agent framework is deferred until a specific requirement needs it.

