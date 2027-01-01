# ADR-0004: AI and MCP service boundary

- Status: Accepted for design; provider and authentication details deferred
- Date: 2027-01-01
- Decision owner: Product Owner / Architecture / Security

## Context

The starter proposes an OpenAI Responses API adapter and authenticated MCP tools. Agent contracts require scoped domain tools, source honesty, uncertainty, and human approval of consequential changes.

## Decision

Keep AI calls behind a server-side provider adapter and have web and MCP operations call the same domain services. Send minimum necessary text for each requested operation; do not send evidence files or secrets. AI may explain and recommend, but domain services validate and persist changes, and the learner approves consequential changes. Do not expose arbitrary SQL, shell, or unrestricted network tools.

## Consequences

- Provider credentials remain server-side and outside Git.
- MCP authentication and consent must be selected and security-reviewed before enabling an externally accessible MCP endpoint.
- AI evaluations must cover grounding, uncertainty, tool choice, authorization denial, and state transitions before release.

## Revisit when

Provider capabilities, data-processing terms, MCP authentication options, or product scope change.
