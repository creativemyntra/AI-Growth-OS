# ADR-0007: Persistent platform and hosting path

- **Status:** Direction approved (2027-01-02); **no cloud resources, billing account, or production deployment are authorized yet.**
- **Date:** 2027-01-01 (direction updated 2027-01-02)
- **Decision owners:** Product Owner and Architecture

## Context

AI Growth OS is planned as a real self-directed learning product with private learner records, a real API, dashboard, learning artifacts/history, and governed AI skills/agents. GitHub Codespaces is the current preview environment, not the permanent home for learner data. The Product Owner asked to evaluate free Firebase/Google/AWS options.

## Approved platform direction (2027-01-02)

Keep PostgreSQL as the canonical domain store and the existing Next.js + FastAPI modular-monolith proposal as the leading design.

- **Development and preview environment:** GitHub Codespaces with a local PostgreSQL instance and **synthetic data only**.
- **Durable production candidate:** Google Cloud Run plus Cloud SQL for PostgreSQL, evaluated and provisioned only after the Product Owner approves billing, hosting timeline, identity provider, spend caps, and data-lifecycle expectations.

**Explicit boundary:** This approval sets the architectural direction only. **No cloud resources are created, no billing account is enabled, and no production deployment is authorized by this ADR.**

## Options considered

### A. Firebase Spark with Firestore

- **Advantages:** documented no-cost Firestore allowance and simple managed client access for a small early workload.
- **Trade-offs:** the core product has relational learner ownership, history, artifacts, assessments, and audit records. Firestore backup, restore, and point-in-time recovery require billing. Cloud Run/Cloud Functions use moves a Firebase project to the Blaze billing plan. A free database allowance alone does not provide the complete secure API and recovery posture required for a real product.
- **Use:** viable only if its data model and explicit backup/API plan meet approved requirements; not the current leading canonical-store candidate.

### B. Google Cloud Run + Cloud SQL for PostgreSQL

- **Advantages:** keeps a relational domain model, server-side API authorization, and managed deployment/data services in one ecosystem. Cloud Run has a free usage allowance.
- **Trade-offs:** Cloud Free Tier requires a billing account; Cloud SQL is usage-priced; quota changes or overage can create costs. Requires a Product Owner-approved spend limit, backup/restore design, and production operations plan.
- **Use:** leading managed production candidate, pending cost and hosting approval.

### C. AWS managed services

- **Advantages:** broad managed compute/database choices and some ongoing free allowances.
- **Trade-offs:** current new-account free plan is time-limited, and an expired free account can suspend resources and make data inaccessible. It is not a safe free-only long-term home for learner records. An AWS paid path remains possible if later requirements favor it.

## Consequences and controls

- Keep database and model-provider interfaces behind application service boundaries.
- Store structured learning history and artifact versions in a relational schema; keep transcripts optional and separately governed.
- Use server-side authorization on every private read/write; never expose model/cloud credentials to browser code.
- Test migrations, cross-user denial, export/deletion, backup restoration, provider outages, usage limits, and cost controls before production.
- Do not send private learner data to an unpaid model tier until its current data terms and retention are reviewed and approved.
- Treat the free tier as an experiment allowance, not an availability, backup, privacy, or production guarantee.

## Resolved direction vs pre-provisioning gates (`#39` / `EP-01`, 2027-01-02)

1. **Resolved in `PD-007` (policy direction):** Synthetic local dev identities in Codespaces; managed OIDC/email-verification provider behind a backend adapter as production candidate; India / single primary region target; **\$0 cloud spend authorized now**; daily automated PostgreSQL backups (7–30 day retention + verified restore test) required before real learner data.
2. **Still gated before any cloud resource or billing is enabled:** exact identity vendor selection, locked cloud region, production hosting timeline, billing account owner, monthly spend cap, alerts, and automatic spend stops.
3. **Resolved in `PD-008`:** Canonical learning history in PostgreSQL; optional raw AI chat transcripts with 30-day rolling retention + learner toggle to disable/delete; editable/deletable visible memory with provenance and last-confirmed date; live deletion immediate with backup expiration disclosed.
4. **Resolved in `PD-005` / `PD-006`:** Multi-learner self-service accounts with email verification and private workspaces; no org/team tenancy in v1.
5. Note on ADR numbering: `docs/ADRs/0006-*.md` is absent on disk (numbering jumps from `0005` to `0007`). Do not fabricate a retrospective ADR-0006 without an explicit Product Owner/Architecture decision.

## Sources

- [Firebase Firestore pricing and backup limits](https://firebase.google.com/docs/firestore/pricing)
- [Firebase pricing-plan behavior](https://firebase.google.com/docs/projects/billing/firebase-pricing-plans)
- [Google Cloud Free Tier](https://docs.cloud.google.com/free/docs/free-cloud-features)
- [AWS Free Tier](https://docs.aws.amazon.com/us_en/awsaccountbilling/latest/aboutv2/free-tier.html)
- [AWS Free Tier FAQ](https://aws.amazon.com/free/free-tier-faqs/)

