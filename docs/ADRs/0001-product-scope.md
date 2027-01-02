# ADR-0001: Initial product scope

- Status: **Superseded in part** by approved `PD-001`–`PD-006` (`docs/PRODUCT/PRODUCT_DECISIONS.md`) and `docs/PRODUCT/REQUIREMENTS_BASELINE.md` v0.2 (reconciled 2027-01-02)
- Date: 2027-01-01 (updated 2027-01-02)
- Decision owner: Product Owner

## Current approved scope (superseding starter single-learner assumptions)

- **Audience & journey:** Product Managers and programme managers building AI products (`PD-001`), following an AI feature from opportunity selection through risk/guardrails, evaluation, launch, and post-launch monitoring (`PD-002`), using a customer-support copilot case study (`PD-003`, `PD-004`).
- **Account & workspace model:** Multiple separately authenticated learners with self-service registration, email verification, and private workspaces (`PD-005`, `PD-006`). Organization/team tenancy remains out of scope for v1.
- **Canonical requirements:** `FR-001`–`FR-017` in `docs/PRODUCT/REQUIREMENTS_BASELINE.md` v0.2 (replacing the starter `FR-001`–`FR-011` scope).
- **Deferred out of scope:** Social, marketplace, payments, certificates, autonomous changes, and native mobile apps remain deferred.

## Historical starter context (2027-01-01)

The original starter archive described a single personal learner, a 10-hour weekly AI and delivery-leadership programme, and `FR-001`–`FR-011`. That single-learner assumption is superseded by `PD-001`–`PD-006`.

## Consequences

- Enforce per-learner ownership and server-side authorization on every private record; keep organization/team tenancy out of v1.
- Product acceptance criteria and user journeys remain required before implementation of each capability.
- Remaining open decisions (identity provider, retention/memory lifecycle, case materials/rubric/thresholds, MCP v1 scope) are tracked in `docs/PRODUCT/REQUIREMENTS_BASELINE.md` and `#39` (`EP-01`).

## Revisit when

The target user, first-release case study, account/tenancy model, or first-release priorities materially change.
