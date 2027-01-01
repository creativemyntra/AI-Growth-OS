# Proposed System Overview
- Next.js web: dashboard, curriculum, library, tracker, project lab, reviews.
- FastAPI modular monolith: identity, goals, curriculum, resources, sessions, assessments, evidence, analytics, audit.
- AI boundary: OpenAI Responses API adapter, retrieval, prompt/version registry and evaluations.
- MCP server: scoped ChatGPT tools calling the same domain services.
- PostgreSQL: canonical records and audit history; object storage for private evidence uploads.

Core entities: User, Goal, Milestone, LearningTrack, Module, Lesson, Resource, Session, Assessment, AssessmentAttempt, Evidence, Project, Recommendation, AuditEvent.

States must distinguish planned/in-progress/completed; submitted/evaluated; unreviewed/verified/stale/unavailable resources. Attendance is not mastery.

AI may propose and explain. Domain services validate identity, permissions, inputs and state transitions. No arbitrary SQL or unrestricted shell/network tools. Use request IDs, idempotency, bounded retries and audit events.
