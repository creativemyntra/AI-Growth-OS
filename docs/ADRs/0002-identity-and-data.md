# ADR-0002: Learner identity and private workspace boundary

- Status: Product account/access model accepted; authentication design and production details deferred
- Date: 2027-01-01
- Decision owner: Product Owner / Security

## Context

The product is personal-first and requires server-side authorization. Production authentication, hosting, retention, and data-residency requirements are not specified.

## Decision

The first real release supports self-service registration without an invitation. Require email verification before private workspace access and apply proportionate registration abuse controls. Each learner has a private workspace; every private record and API operation is scoped server-side to the authenticated learner. Reject anonymous or unverified access and requests that attempt to substitute another owner identifier. Organization/team tenancy is out of scope. The identity provider, sign-in methods, session mechanism, hosting, and production data residency remain undecided and require their own review. Codespaces development identities may use synthetic data only and must not be described as production authentication. Send only the minimum learner or lesson text needed for an explicitly requested AI operation. Never send secrets. Exclude evidence files from model requests.

## Consequences

- Local development may use clearly isolated synthetic learner identities, but they must not be represented as production authentication.
- Before identity implementation, select the authentication and session approach and complete a threat model. Prove registration abuse controls, verification gating, cross-account read/write denial, anonymous denial, session revocation, and owner-identifier tampering denial.
- Before production use, confirm provider terms, session/token lifecycle, data residency, recovery and deletion behavior, and deployment boundaries.
- Logging must omit tokens and sensitive request payloads.

## Revisit when

Organization/team tenancy, externally accessible deployment, or a change to learner isolation is proposed.

