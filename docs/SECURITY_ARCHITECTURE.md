---
title: Security Architecture
subtitle: Sonali Bank Local AI Banking Chatbot and Knowledge Management System
doc_id: SBL-AICB-SEC-001
version: 1.1
status: Issued with release 1.0
date: 13 December 2026
prepared_by: Naorin Islam Rupon (Intern), with engineering assistance
classification: Internal - Project Documentation
history:
  - 1.0 | 13 December 2026 | Design baseline for implementation | Project team
  - 1.1 | 13 December 2026 | Updated to match the implemented system | Project team
---

Document: SBL-AICB-SEC-001, version 1.0. Traces to SRS NFR-SEC-01..15, FR-AUTH-01..07, SEC-01..05.

# 1. Assets and Threats

| Asset | Threat | Primary controls |
|---|---|---|
| Correctness of published answers | Hallucination, poisoned documents, prompt injection | Approved-only index, numeric validation, delimited context, injection screening at input and ingestion |
| Administrative functions | Credential stuffing, session theft, CSRF, privilege escalation | Argon2id, lockout, login rate limit, HttpOnly SameSite=Strict cookies, CSRF double-submit, server-side RBAC |
| Customer privacy | Sensitive numbers in chat, cross-session leakage, log exposure | Masking before storage, hashed session IDs, per-session queries, log redaction, 30-day retention |
| Secrets and internals | Leakage via errors, prompts, files | Error sanitisation, prompt never returned, env-only secrets, `.env` git-ignored |
| Availability | Request floods, oversized payloads, expensive queries | Rate limits (Redis, in-process fallback), body limits, LLM concurrency semaphore, timeouts |
| Host | Malicious uploads | Signature/size checks, generated file names outside web root, parse-only (never execute), PyMuPDF in backend only |

# 2. Trust Boundaries

1. Internet → Nginx (TLS, headers, size limits, `/metrics` and `/api/v1/docs` blocked in production).
2. Nginx → backend public router (`/api/v1/chat`, `/branches`, `/atms`, `/health`): anonymous, rate-limited, no admin dependencies imported.
3. Nginx → backend admin routers: require `require_role(...)` dependency on every route; mutating routes also require `verify_csrf`.
4. Backend → data stores on a private network; credentials from environment.
5. Retrieved document text → LLM: untrusted data inside `<source>` blocks.

# 3. Authentication and Sessions

- Login: username + password; Argon2id (argon2-cffi defaults: t=3, m=64 MiB, p=4); generic failure message; constant-time path for unknown users.
- 5 consecutive failures lock the account 15 minutes; 10 login attempts/minute/IP.
- Success issues: `sbl_access` (JWT HS256, 15 min, HttpOnly, Secure in production, SameSite=Strict, path `/api`), `sbl_refresh` (random 256-bit, stored as SHA-256, absolute 8 h, path `/api/v1/auth`), `sbl_csrf` (random, readable cookie; must equal `X-CSRF-Token` header on POST/PUT/PATCH/DELETE).
- Logout revokes the session row. Disabling a user revokes all sessions.
- No default accounts: `scripts/create_admin.py` creates the first super admin and enforces length ≥ 12 with mixed character classes.

# 4. Authorisation (RBAC)

| Capability | viewer | knowledge_admin | super_admin |
|---|---|---|---|
| Dashboard overview, document list/preview, reports | yes | yes | yes |
| Approve / reject / archive / update / upload / import / export | no | yes | yes |
| Sources, collection runs, indexing | no | yes | yes |
| Audit log | own actions | own actions | all |
| User management | no | no | yes |

# 5. LLM-specific Controls (OWASP LLM Top 10 2025)

| Risk | Control |
|---|---|
| LLM01 Prompt injection | Input pattern screen (bn/en) → refusal without LLM call; system prompt precedence statements; source text in delimited blocks; ingestion-time flagging |
| LLM02 Sensitive information disclosure | Model only sees public approved content; masking of user-supplied numbers; output leak check |
| LLM04 Data and model poisoning | Human approval gate; provenance (URL, hash, collector run) per version |
| LLM05 Improper output handling | Frontend renders text/safe Markdown only; CSP forbids inline script |
| LLM06 Excessive agency | Model has no tools and no write access |
| LLM07 System prompt leakage | Prompt server-side; validator replaces leaking answers |
| LLM09 Misinformation | Numeric grounding validator, citations, verification date, refusal path |
| LLM10 Unbounded consumption | Rate limits, max input 1,000 chars, max 900 output tokens (LLM_MAX_TOKENS), concurrency semaphore, timeouts |

# 6. HTTP Hardening

Headers set by backend middleware and repeated in Nginx: `Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'self' https://www.sonalibank.com.bd; base-uri 'none'; form-action 'self'`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy: camera=(), microphone=(), geolocation=()`, `Strict-Transport-Security: max-age=31536000; includeSubDomains` (TLS only), `Cross-Origin-Opener-Policy: same-origin`. CORS: explicit `CORS_ORIGINS` list. TLS 1.2+ with modern ciphers in `docker/nginx/nginx.conf`.

# 7. Logging, Audit and Retention

- JSON logs with request ID; a redaction filter masks digit runs ≥ 6, `password`, `token`, `cookie` fields.
- Audit log is append-only (database trigger) and records login success/failure, logout, user changes, approvals, rejections, archives, uploads, imports, exports, source changes, collection and indexing runs.
- Conversations older than `CHAT_RETENTION_DAYS` (default 30) are purged daily; audit logs retained per bank policy (default indefinite).

# 8. Supply Chain

`pip-audit` and `npm audit --omit=dev` run in `scripts/security_scan.sh`; results are recorded in the final report. Container images pinned by tag; models pulled from the Ollama registry by name and recorded with digest.

# 9. Residual Risks

- A novel injection phrased unlike known patterns can reach the model; the prompt structure and validator limit impact to the answer text, which carries no privileges.
- Administrators can approve incorrect content; mitigated by side-by-side preview and the audit trail, not eliminated.
- Wording errors in non-numeric statements are not mechanically detectable; evaluation measures faithfulness on the test set.
