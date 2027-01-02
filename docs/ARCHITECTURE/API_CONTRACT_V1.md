# Versioned API Contract v1 (Phase 0 / `EP-02`)

- **Status:** Draft contract for QA/Security review (`#40`) — **no API server (`services/api/`) exists yet.**
- **Aligned with:** `PD-005`–`PD-010`, `FR-001`–`FR-017` (`docs/PRODUCT/REQUIREMENTS_BASELINE.md` v0.2), `docs/ARCHITECTURE/DOMAIN_MODEL_AND_MIGRATIONS.md`, `docs/SECURITY/IDENTITY_AND_DATA_THREAT_MODEL.md`.
- **Base prefix:** `/api/v1` (breaking changes require `/api/v2`).
- **Post-v1 MCP reuse (`PD-010`):** All business logic lives in typed Python domain services behind the HTTP router so future Phase 4 MCP tools can invoke the exact same authorization, validation, idempotency, and audit layer without duplicating rules.

## 1. Authentication & Authorization Boundary

1. **Identity adapter interface (`PD-007`):**
   - Backend validates incoming credentials via an abstract `IdentityProvider` protocol returning `{auth_subject, email, email_verified}`.
   - **Dev/preview (`APP_ENV=development` only):** `SyntheticLocalIdentityProvider` enabled only on loopback/Codespaces; MUST fail closed at startup if `APP_ENV=production`.
   - **Production candidate:** Managed OIDC/email-verification adapter (exact vendor locked at pre-provisioning gate).
2. **Mandatory checks on every private endpoint:**
   - Authenticated session/token present and not revoked (`401 Unauthorized` otherwise).
   - `email_verified_at IS NOT NULL` and `learners.status == 'active'` (`403 Forbidden` with `code: "email_verification_required"` otherwise).
   - **Server-side ownership:** Domain services scope every read/write to `authenticated_learner.id`. Client-supplied `learner_id` / `owner_id` fields are rejected consistently via `extra="forbid"` (`422 validation_error`) and logged as a redacted security audit event (`security.ownership_field_rejected`).
   - **Cross-account denial:** Requesting another learner's resource UUID returns `404 Not Found` (preventing resource-ID enumeration) and records a redacted security audit event.

## 2. Standard Request, Response & Error Envelopes

- **Correlation ID:** Every request accepts or generates `X-Request-ID` (UUID); echoed in response headers and logged in structured events and `audit_events`.
- **Idempotency (`FR-014`):** All non-idempotent state-changing `POST` endpoints (`learning-sessions`, `artifacts`, `evidence`, `assessments`, `privacy/exports`, `privacy/deletions`) accept `Idempotency-Key` (max 128 ASCII chars):
  - Same `(learner_id, endpoint_key, idempotency_key)` + same request payload hash → replay stored status & body (`X-Idempotent-Replay: true`).
  - Same key + different payload hash → `409 Conflict` (`code: "idempotency_key_conflict"`).
- **Pagination:** List endpoints accept `?limit=` (default `25`, max `100`) and `?cursor=` (opaque) and return `{ "items": [...], "next_cursor": string | null }`.
- **Standard error envelope:**

```json
{
  "error": {
    "code": "validation_error",
    "message": "Human-readable safe summary (never stack traces or SQL)",
    "request_id": "00000000-0000-0000-0000-000000000000",
    "details": []
  }
}
```

| HTTP Status | `error.code` | When used |
|---|---|---|
| `400` | `invalid_request` | Malformed JSON, invalid cursor, disallowed query param |
| `401` | `authentication_required` | Missing, expired, or revoked session/token |
| `403` | `email_verification_required` / `forbidden` | Unverified email or forbidden action |
| `404` | `not_found` | Missing record **or** record owned by another learner |
| `409` | `idempotency_key_conflict` / `invalid_state_transition` | Conflicting retry or illegal state-machine transition |
| `422` | `validation_error` | Schema validation failure (Pydantic strict mode) |
| `429` | `rate_limited` / `quota_exceeded` | Rate limit or AI usage budget exhausted (with `Retry-After`) |
| `503` | `ai_provider_unavailable` | Upstream model error/timeout; core non-AI endpoints stay healthy |

## 3. v1 Endpoint Inventory

| Area | Method & Path | Req IDs | Notes |
|---|---|---|---|
| Health | `GET /api/v1/health` | `FR-014` | Public liveness check; no DB details or secrets |
| Auth / Me | `POST /api/v1/auth/register` | `FR-013`, `PD-006` | Self-service registration; rate-limited + abuse controls; triggers verification |
| Auth / Me | `POST /api/v1/auth/verify-email` | `FR-013`, `PD-006` | Single-use expiring verification token |
| Auth / Me | `POST /api/v1/auth/logout` / `POST /api/v1/auth/sessions/revoke-all` | `FR-013` | Revokes current or all learner sessions |
| Auth / Me | `GET /api/v1/me` / `PATCH /api/v1/me/preferences` | `FR-012`, `PD-008` | Profile & `transcripts_enabled` toggle |
| Goals | `GET/POST /api/v1/goals`, `GET/PATCH /api/v1/goals/{goal_id}` | `FR-001` | CRUD; audit logged; learner-owned |
| Milestones | `GET/POST /api/v1/goals/{goal_id}/milestones`, `PATCH /api/v1/milestones/{id}` | `FR-001` | Explicit status transitions |
| Curriculum | `GET /api/v1/tracks`, `GET /api/v1/tracks/{slug}/stages` | `FR-002` | Read-only versioned hierarchy + learner progress overlay |
| Materials | `GET/POST /api/v1/materials`, `GET/PATCH /api/v1/materials/{id}` | `FR-003` | Validates URL schemes (`https:` only; SSRF guard); exposes verification/access state |
| Sessions | `GET/POST /api/v1/learning-sessions`, `POST /api/v1/learning-sessions/{id}/{action}` | `FR-004` | `action` in `start \| pause \| resume \| complete`; idempotent; never fabricates elapsed time |
| Artifacts | `GET/POST /api/v1/artifacts`, `GET/POST /api/v1/artifacts/{id}/revisions` | `FR-005` | Preserves `learner` vs `ai_suggestion` authorship |
| Evidence | `GET/POST /api/v1/evidence`, `PATCH /api/v1/evidence/{id}` | `FR-006` | Links to source/stage/artifact/goal; explicit verification state |
| Assessments | `GET/POST /api/v1/assessments` | `FR-007`, `PD-009` | **Formative-only in v1:** rejects `numeric_score` or `rubric_version` while no approved rubric exists |
| AI Coach | `POST /api/v1/coach/respond` | `FR-008`, `FR-009`, `FR-015` | Bounded modes (`hint`, `socratic`, `plan`, `review`); labels sourced facts vs generated advice; never auto-mutates goals/sessions |
| Weekly Review | `GET /api/v1/reviews/weekly` | `FR-010`, `FR-011` | Derived strictly from persisted records; zero inference from chat transcripts |
| Memory | `GET/POST /api/v1/memory`, `PATCH/DELETE /api/v1/memory/{id}` | `FR-012`, `PD-008` | Editable/deletable with provenance and `last_confirmed_at` |
| Transcripts | `GET /api/v1/transcripts`, `DELETE /api/v1/transcripts/{id}` (and `DELETE /api/v1/transcripts`) | `FR-012`, `PD-008` | Optional; empty when `transcripts_enabled=false`; immediate live delete |
| Privacy | `POST /api/v1/privacy/exports`, `GET /api/v1/privacy/exports/{id}` | `FR-016` | Authenticated export scoped to learner |
| Privacy | `POST /api/v1/privacy/deletions`, `GET /api/v1/privacy/deletions/{id}` | `FR-016`, `PD-008` | Immediate live deletion of transcripts, visible memory, and account records; response includes 7–30 day backup expiration notice |

**Deferred post-v1 (`PD-010`):** No `/mcp` or ChatGPT sync routes are exposed in v1.

## 4. Input Validation & Safe Defaults

- Strict Pydantic v2 models with `extra="forbid"` to prevent mass-assignment (including `learner_id`, `role`, `numeric_score`, `email_verified_at`).
- Payload size limits: `64 KiB` default for JSON bodies; explicit higher ceiling (`256 KiB`) only for artifact revision markdown.
- Material URL validation: allow `https://` only; block loopback, link-local, private RFC 1918/4193 IP ranges, and `file://`/`javascript:` schemes (SSRF defense).
- AI coach responses return structured JSON distinguishing `sourced_facts[]`, `generated_suggestions[]`, `uncertainty_notes[]`, and `follow_up_question`.
