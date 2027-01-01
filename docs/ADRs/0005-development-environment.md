# ADR-0005: Development environment baseline

- Status: Accepted for initial development
- Date: 2027-01-01
- Decision owner: Engineering

## Context

The starter provides a Codespaces devcontainer using the Universal image, Node 22, Python 3.12, and forwarded ports 3000 and 8000. It contains no app manifests or database service.

## Decision

Retain the provided devcontainer versions and ports. Treat Codespaces as the initial development target. Do not add a database container or install application dependencies until the first approved code slice defines its needs. Keep `.env.example` as documentation only; never commit real credentials.

## Consequences

- The current Codespaces definition is a baseline, not a verified working application environment.
- The first implementation slice must add only the dependencies and services it actually needs, with a repeatable post-create setup.
- Production hosting and release automation require separate decisions and approval.

## Revisit when

The approved application slice requires a database, additional services, or different runtime versions.
