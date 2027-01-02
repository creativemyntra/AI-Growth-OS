# Identity, Data Classification, Threat Model & Cost Controls (`EP-02`)

- **Status:** Draft security contract for independent Security/QA review (`#40`) — **mandatory gate before any app runtime code or real learner data.**
- **Aligned with:** `PD-005`–`PD-010`, `FR-012`–`FR-016`, `ADR-0004`, `ADR-0007`, `docs/SECURITY/SECURITY_BASELINE.md`.

## 1. Data Classification

| Class | Examples | Storage & Encryption | Model-Provider Rule |
|---|---|---|---|
| **Restricted / Secrets** | API keys, DB credentials, signing keys, raw session tokens | Environment / secret manager only; hashed tokens at rest; **never in Git, logs, or browser code** | **Never sent to any model** |
| **Private Personal / Learner Data** | `email`, `auth_subject`, goals, reflections, artifacts, evidence notes, visible memory, `ai_chat_transcripts` | PostgreSQL with TLS in transit and managed encryption at rest before real learner data | Minimized context only; **no unpaid/unreviewed model tier** (`ADR-0007`) |
| **Operational / Audit Metadata** | `correlation_id`, action, resource type/ID, outcome, latency, token counts, cost estimate | PostgreSQL append-only `audit_events` & `ai_usage_ledger` (no raw prompt dumps or secrets) | Never required in model prompt |
| **Public / Synthetic Curriculum** | Versioned support-copilot starter pack (`is_synthetic=true`), public docs metadata | Repository seed / PostgreSQL | Safe for dev/eval |

## 2. Regional Privacy Compliance Note (`PD-007`)

- Because **India** is the target primary region candidate (`PD-007`), **if an India region is locked at the pre-provisioning gate**, validate compliance with India's **Digital Personal Data Protection (DPDP) Act** (notice, consent for optional transcripts, data-principal access/correction/erasure rights, grievance contact, and breach-notification runbook) before collecting real learner data.

## 3. Identity & Registration-Abuse Controls (`PD-006`, `FR-013`)

Before `apps/web/` + `services/api/` identity implementation is labeled `agent-ready`, automated tests MUST verify these enforceable controls and initial measurable thresholds:

| Control | Initial Threshold / Behavior | Failure / Abuse Response |
|---|---|---|
| Registration rate limit | Max `5` registrations / hour / IP and `3` verification resends / hour / email | `429 rate_limited` + `Retry-After`; redacted audit event |
| Email verification gate | All private API routes require `email_verified_at IS NOT NULL` | `403 email_verification_required` |
| Verification / reset token TTL | Single-use cryptographically random token; `24h` (verify) / `1h` (reset); stored hashed | Reject expired/reused token (`400`) without leaking account existence |
| Login brute-force protection | Max `10` failed attempts / 15 min / account+IP → temporary `15 min` cooldown | `429 rate_limited`; generic error message (no user enumeration) |
| Session lifetime & revocation | HttpOnly, Secure, SameSite=Lax cookies (or short-lived opaque/JWT tokens); idle timeout `7 days`, absolute `30 days`; instant revocation on logout / `revoke-all` / account deletion | `401 authentication_required` immediately after revocation |
| Cross-account & ID tampering | `extra="forbid"` rejects client-supplied `learner_id`; foreign UUID returns `404` | Security audit event logged without leaking victim data |
| Dev identity guard | `SyntheticLocalIdentityProvider` refuses to initialize when `APP_ENV=production` | Fail-closed startup crash |

*(Note: numeric rate-limit thresholds above are initial security baselines and may be tuned with Product Owner/Security approval after observing real traffic; they are NOT product launch KPIs, which remain TBD per `PD-009`.)*

## 4. Threat Register & Mitigations

| ID | Threat | Severity | Mitigation | Verification Test |
|---|---|---|---|---|
| **T-01** | Cross-account read/write (IDOR / BOLA) | Critical | Server-side `WHERE learner_id = :auth_id`; `extra="forbid"`; foreign ID returns `404` | Negative API tests with `learner-a` / `learner-b` across every entity |
| **T-02** | Unverified account accessing private records or spamming sign-ups | High | Email verification gate (`PD-006`) + IP/email rate limits + single-use hashed tokens | Automated test verifying `403` pre-verification and `429` over threshold |
| **T-03** | Prompt injection in retrieved materials or learner text | High | Treat all curriculum/retrieved/user text as untrusted data delimiters; coach cannot directly execute DB writes, shell commands, or goal/session mutations | Prompt-injection eval suite (`AT-013`) confirming no unauthorized tool/state change |
| **T-04** | SSRF via learner-submitted material URLs | High | Allow `https://` only; block RFC 1918, loopback, link-local (`169.254.169.254`), IPv6 private ranges; no blind server-side URL fetch in v1 | Unit tests for blocked URLs and schemes |
| **T-05** | Secret / token / prompt leakage in logs or browser | Critical | Server-side model adapter only; structured logging allowlist; zero raw prompts/tokens in `audit_events` or `ai_usage_ledger` | Log-redaction unit tests + CI secret scanning |
| **T-06** | Incomplete deletion / misleading privacy promise | High | Immediate live-DB deletion covering **raw AI chat transcripts, visible learner memory, AND full account/canonical records** (`PD-008`); explicit disclosure that encrypted backups expire within the approved **7–30 day** retention window | Integration test verifying live rows deleted & backup-expiry notice returned (`AT-014`) |
| **T-07** | Cost blowout / quota exhaustion (DoS on AI spend) | High | Per-learner daily token/request caps + global monthly budget gate + bounded timeouts/retries | Simulated quota/provider outage tests (`AT-009`) |
| **T-08** | Supply-chain / dependency vulnerabilities | High | Lockfiles, CI dependency audit, static security checks, secret scanning before production | CI security checks (configured per stack once app is scaffolded) |

## 5. Model-Provider Adapter & Cost-Control Contract (`FR-015`)

- **Single server-side adapter:** All model calls pass through a `ModelProvider` interface; browser code never receives provider keys or calls model endpoints directly.
- **No unapproved data sharing:** Private learner data MUST NOT be sent to unpaid/free model tiers unless the provider's data-retention/no-training terms are reviewed and approved (`ADR-0007`).
- **Fail-safe budget & rate controls:**
  - **Per-request cap:** Bounded max input/output tokens and request timeout (`<= 30s`); max `1` transient retry with backoff.
  - **Per-learner & global caps:** Tracked in `ai_usage_ledger`. Exact dollar caps remain **gated at \$0 until the Product Owner authorizes cloud/model billing (`PD-007`)**.
  - **At quota exhaustion or provider outage:** Return `429 quota_exceeded` or `503 ai_provider_unavailable` with a clear, non-destructive user message; **core learning tracker, library, goals, sessions, and artifacts remain fully usable (`AT-009`).**
  - **No silent degradation or fake advice:** Never return fabricated AI feedback or citations when a provider call fails.

## 6. Deferred Attack Surface (`PD-010`)

- Authenticated MCP (`FR-017`) is **deferred to post-v1 (Phase 4)**, eliminating OAuth-client/MCP-tool exposure in v1. A separate MCP threat-model addendum is mandatory before Phase 4 implementation begins.
