# ADR-0007: Persistent platform and hosting path

- **Status:** Proposed; Product Owner decision required before cloud resources, billing, or production deployment.
- **Date:** 2027-01-01
- **Decision owners:** Product Owner and Architecture

## Context

AI Growth OS is planned as a real self-directed learning product with private learner records, a real API, dashboard, learning artifacts/history, and governed AI skills/agents. GitHub Codespaces is the current preview environment, not the permanent home for learner data. The Product Owner asked to evaluate free Firebase/Google/AWS options.

## Candidate direction

Keep PostgreSQL as the canonical domain store and the existing Next.js + FastAPI modular-monolith proposal as the leading design. For Codespaces, use a local development PostgreSQL instance with synthetic data. For a later durable environment, evaluate Google Cloud Run plus Cloud SQL for PostgreSQL after the Product Owner approves billing, hosting, identity, and data-lifecycle expectations.

This is a proposal, not an accepted implementation decision. No cloud resource or billing account is authorized by this ADR.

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

## Approval still required

1. First-release account/tenant model.
2. Cloud provider and production hosting timeline.
3. Acceptable monthly spend, billing account owner, alerts, and automatic spend stops.
4. Identity provider, data residency, transcript retention, and managed backup policy.

## Sources

- [Firebase Firestore pricing and backup limits](https://firebase.google.com/docs/firestore/pricing)
- [Firebase pricing-plan behavior](https://firebase.google.com/docs/projects/billing/firebase-pricing-plans)
- [Google Cloud Free Tier](https://docs.cloud.google.com/free/docs/free-cloud-features)
- [AWS Free Tier](https://docs.aws.amazon.com/us_en/awsaccountbilling/latest/aboutv2/free-tier.html)
- [AWS Free Tier FAQ](https://aws.amazon.com/free/free-tier-faqs/)

