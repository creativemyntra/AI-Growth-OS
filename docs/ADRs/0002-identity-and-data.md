# ADR-0002: Personal identity and learner data boundary

- Status: Accepted for initial development; production details deferred
- Date: 2027-01-01
- Decision owner: Product Owner / Security

## Context

The product is personal-first and requires server-side authorization. Production authentication, hosting, retention, and data-residency requirements are not specified.

## Decision

Design the first local/Codespaces slice for one learner. Do not add organization tenancy or public sign-up. Keep authorization in domain/API boundaries so managed OIDC can be introduced before any multi-user or production deployment. Send only the minimum learner or lesson text needed for an explicitly requested AI operation. Never send secrets. Exclude evidence files from model requests.

## Consequences

- Local development may use a clearly isolated development identity, but it must not be represented as production authentication.
- Before production or multi-user access, select an OIDC provider, define session/token handling, complete a threat model, and verify per-user isolation.
- Logging must omit tokens and sensitive request payloads.

## Revisit when

Any hosted, multi-user, or externally accessible deployment is proposed.
