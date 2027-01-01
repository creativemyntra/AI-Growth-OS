# ADR-0003: Evidence references and learner record lifecycle

- Status: Accepted for initial development; production policy deferred
- Date: 2027-01-01
- Decision owner: Product Owner / Security

## Context

FR-005 calls for evidence linked to lessons and goals. The architecture proposes private object storage, but the first release does not require file uploads. Export and deletion are part of FR-011.

## Decision

Start with private evidence metadata and user-provided links. Do not implement file uploads in the initial slice. Design learner records for user export and deletion. Set no production retention period until hosting and legal/privacy requirements are known.

## Consequences

- Avoids introducing file scanning, object storage, and upload authorization before those needs are confirmed.
- URL validation and safe rendering still apply to stored links.
- Revisit uploads only with a defined access model, size/type limits, malware scanning, retention, and deletion behavior.

## Revisit when

Learners need direct file attachments or a deployment requires a formal retention policy.
