---
title: API Documentation
subtitle: Sonali Bank Local AI Banking Chatbot and Knowledge Management System
doc_id: SBL-AICB-API-001
version: 1.0
status: Issued with release 1.0
date: 13 December 2026
prepared_by: Naorin Islam Rupon (Intern), with engineering assistance
classification: Internal - Project Documentation
history:
  - 1.0 | 13 December 2026 | Endpoint reference generated from the application; protocol sections written | Project team
---

# 1. Overview

The backend exposes one HTTP API under the prefix `/api/v1`. It has two strictly separated surfaces:

| Surface | Paths | Who uses it | Authentication |
|---|---|---|---|
| Public | `/api/v1/chat*`, `/api/v1/branches`, `/api/v1/atms`, `/api/v1/health*` | Customer chat interface | None; an anonymous chat-session cookie identifies the browser's own history |
| Administrative | `/api/v1/auth/*`, `/api/v1/documents*`, `/api/v1/knowledge*`, `/api/v1/sources*`, `/api/v1/collections*`, `/api/v1/indexing*`, `/api/v1/admin*` | Knowledge administration dashboard | Signed-in administrator session, role check and CSRF token |

No public endpoint can read or change administrative data, and no administrative endpoint accepts the public chat-session cookie as authentication. The security test suite checks every administrative operation for this (`tests/security/test_security.py`).

All requests and responses use JSON (UTF-8) unless stated. Interactive OpenAPI documentation is served at `/api/v1/docs` in development only; it is disabled in production and blocked at the edge proxy.

# 2. Conventions

## 2.1 Errors

Every error uses one envelope. Messages never contain stack traces, file paths, SQL or internal identifiers.

```
{"error": {"code": "not_found", "message": "Document not found", "request_id": "6cc4494405d04a4d943a26724f781a2a", "details": null}}
```

| HTTP status | code | Meaning |
|---|---|---|
| 401 | not_authenticated | No valid session, session expired, account disabled, or failed login (same message for every login failure) |
| 403 | csrf_failed | Missing or mismatched X-CSRF-Token on a state-changing administrative request |
| 403 | forbidden | Signed in, but the role is not sufficient |
| 404 | not_found | Resource absent, or belongs to another chat session (indistinguishable by design) |
| 409 | conflict | State conflict, for example an index job already running or a duplicate username |
| 409 | no_original | Re-extraction requested but the original file is not available |
| 413 | payload_too_large | Body over the limit (16 KB for public JSON, 25 MB for uploads) |
| 415 | unsupported_media_type | Upload is not a PDF by file signature |
| 422 | validation_error | Request failed validation; `details` lists the fields |
| 429 | rate_limited | Rate limit exceeded; the `Retry-After` header gives seconds to wait |

The `request_id` is also returned in the `X-Request-ID` response header and appears in the server log line for the request, so a reported problem can be traced without exposing internals.

## 2.2 Pagination

List endpoints accept `page` (from 1) and `page_size` (maximum 100) and return `{"items": [...], "total": N, "page": P, "page_size": S}`.

## 2.3 Rate limits

| Bucket | Limit | Applies to |
|---|---|---|
| chat | 20 requests per minute and 300 per day per client | `POST /chat`, `POST /chat/stream` |
| public | 120 requests per minute per client | other public endpoints |
| login | 10 requests per minute per client | `POST /auth/login`, `POST /auth/refresh` |

The client is the connecting IP address. `X-Forwarded-For` is honoured only when the connection comes from a configured trusted proxy (`TRUSTED_PROXIES`), so a client cannot change its identity by sending the header. Limits are counted in Redis; if Redis is unavailable an in-process counter is used. Nginx applies an additional coarse per-IP limit.

# 3. Public Chat

## 3.1 Ask a question

`POST /api/v1/chat`

```
{"message": "What is the minimum deposit for a current account?", "language": "auto", "conversation_id": null}
```

`language` is `auto`, `bn` or `en`. With `auto`, the answer language follows the script of the question. `message` is 1 to 1,000 characters. The first response sets the `sbl_chat_sid` cookie (HttpOnly, SameSite=Lax, Secure in production, path `/api/v1/chat`), which identifies the browser's own conversation history; only its SHA-256 hash is stored.

Response (values from a real answer; the text is shortened here):

```
{"answer": "The minimum deposit for a current account is BDT 2,000 - 5,000 [1].\n\nInformation last verified: 2026-12-13",
 "language": "en", "intent": "deposit",
 "citations": [{"id": 1, "title": "Sonali Bank Deposit Accounts & Recurring Deposit Schemes",
                "url": "https://www.sonalibank.com.bd/deposit-scheme/deposit-rd-accounts.php", "category": "deposit",
                "last_verified_at": "2026-12-13T15:04:11+00:00", "publication_date": null, "excerpt": "..."}],
 "last_verified": "2026-12-13", "refused": false, "conversation_id": "...", "message_id": "...", "cached": false,
 "timings": {"embed_ms": 210, "search_ms": 35, "rerank_ms": 1520, "retrieval_ms": 1780, "llm_ms": 7400, "total_ms": 9300}}
```

| Field | Meaning |
|---|---|
| answer | Validated answer text with citation markers [n] that refer to `citations[].id` |
| citations | Only approved official sources actually used; `url` is always an official bank address |
| refused | true when the assistant declined: no verified information, out of scope, unsafe request or service unavailable |
| intent | Classified topic: deposit, loan, service, policy, faq, atm, branch, general, greeting, out_of_scope, or blocked (injection attempt) |
| cached | true when the answer came from the answer cache (same question, same knowledge-base version) |

Personal identifiers in the question (account or card numbers, OTP or PIN values) are masked before storage and logging, and the answer begins with a warning not to share them.

## 3.2 Streaming

`POST /api/v1/chat/stream` takes the same body and returns `text/event-stream`:

| Event | Data | Meaning |
|---|---|---|
| meta | `{"type": "meta", "language": "en", "intent": "loan"}` | Sent once when retrieval is complete |
| delta | `{"type": "delta", "text": "..."}` | Provisional text as the model generates it |
| final | the full response object of section 3.1 | The validated answer. It replaces everything shown from `delta` events |

Clients must render `final.answer` as the answer of record: validation can correct or replace the provisional text (for example an unsupported figure is removed).

## 3.3 History, feedback and suggestions

`GET /api/v1/chat/history` returns the conversations of the current chat session only (up to 50, newest first). `DELETE /api/v1/chat/history` deletes all of them, or one when `conversation_id` is given. `POST /api/v1/chat/feedback` with `{"message_id": "...", "rating": "helpful" | "not_helpful", "comment": "optional"}` records feedback on an answer of the same session. `GET /api/v1/chat/suggestions?language=bn` returns the suggested starter questions. Conversations are deleted automatically after the retention period (30 days by default).

# 4. Public Directory

`GET /api/v1/branches` and `GET /api/v1/atms` search the approved branch and ATM records: `q` (free text), `district`, `division`, `page`, `page_size`. Only records from approved documents are returned. Unknown fields are `null`; they are never guessed.

# 5. Administrative Authentication

## 5.1 Sign in

`POST /api/v1/auth/login` with `{"username": "...", "password": "..."}`. On success the response body is the user profile (`MeOut`) and three cookies are set:

| Cookie | Content | Flags | Path | Lifetime |
|---|---|---|---|---|
| sbl_access | Signed access token (JWT, HS256) | HttpOnly, SameSite=Strict, Secure in production | /api | 15 minutes |
| sbl_refresh | Opaque refresh token; only its SHA-256 hash is stored | HttpOnly, SameSite=Strict, Secure in production | /api/v1/auth | until the 8-hour absolute session limit |
| sbl_csrf | Random CSRF token | readable by the page script, SameSite=Strict, Secure in production | / | same as the refresh token |

Tokens are never returned in a response body. Five failed attempts lock the account for 15 minutes; every failure, including an unknown username or a locked account, returns the same 401 message.

## 5.2 Session renewal and sign-out

`POST /api/v1/auth/refresh` rotates the refresh token and issues a new access token; reuse of an old refresh token fails. `POST /api/v1/auth/logout` revokes the session and clears the cookies. `GET /api/v1/auth/me` returns the signed-in user.

## 5.3 CSRF protection

Every administrative request other than GET must send the header `X-CSRF-Token` with the value of the `sbl_csrf` cookie. The server checks that the header equals the cookie and matches the hash stored with the session. The dashboard's HTTP client does this automatically.

## 5.4 Roles

| Role | Can |
|---|---|
| viewer | Read documents, records, sources, collection runs, index status, reports, feedback and the audit log |
| knowledge_admin | Everything a viewer can, plus upload, edit, approve, reject, archive, restore and re-extract documents, import and export JSON, manage sources, start collection runs and index jobs |
| super_admin | Everything, plus manage administrator accounts |

Every state-changing administrative action is written to the append-only audit log (a database trigger refuses updates and deletes).

# 6. Verification Workflow through the API

1. Content arrives as a new document or a new version with status `pending` (collection run, `POST /documents/upload`, `POST /knowledge/import`, or `POST /documents/{id}/reextract`).
2. A knowledge administrator reviews the extracted text (`GET /documents/{id}/versions/{v}`) against the original (`.../raw`, served as an attachment).
3. `POST /documents/{id}/approve` makes the current version live and schedules indexing; `POST /documents/{id}/reject` with a reason rejects it. Rejecting a pending new version of an approved document keeps the approved version live.
4. Only approved versions are embedded and retrieved. Archiving removes the document's vectors; the retriever also checks every vector hit against PostgreSQL, so stale vectors cannot be served.

`POST /indexing/run` with `{"kind": "full"}` rebuilds the vector index into a new collection and switches the alias atomically; `{"kind": "incremental"}` indexes approved documents whose vectors are missing or stale and removes vectors of documents that are no longer approved. Only one index job runs at a time (409 otherwise).

# 7. Endpoint Reference

Access: who may call the endpoint. CSRF: whether the X-CSRF-Token header must match the sbl_csrf cookie. Limit: the rate-limit bucket applied by the API (Nginx applies an additional coarse per-IP limit).

## Health

| Method | Path | Access | CSRF | Limit | Parameters | Body | Success | Purpose |
|---|---|---|---|---|---|---|---|---|
| GET | `/api/v1/health` | Public | no | - | - | - | 200: - | Live |
| GET | `/api/v1/health/ready` | Public | no | - | - | - | 200: - | Ready |

## Public chat

| Method | Path | Access | CSRF | Limit | Parameters | Body | Success | Purpose |
|---|---|---|---|---|---|---|---|---|
| POST | `/api/v1/chat` | Public | no | chat (20/min, 300/day per client) | - | ChatRequest (application/json) | 200: ChatResponse | Chat |
| POST | `/api/v1/chat/stream` | Public | no | chat (20/min, 300/day per client) | - | ChatRequest (application/json) | 200: - | Server-Sent Events: `meta`, provisional `delta` chunks, then `final` with the validated answer. |
| GET | `/api/v1/chat/history` | Public | no | public (120/min per client) | - | - | 200: list of ConversationOut | History |
| DELETE | `/api/v1/chat/history` | Public | no | public (120/min per client) | conversation_id? | - | 200: - | Clear History |
| POST | `/api/v1/chat/feedback` | Public | no | public (120/min per client) | - | FeedbackRequest (application/json) | 200: - | Feedback |
| GET | `/api/v1/chat/suggestions` | Public | no | public (120/min per client) | language? | - | 200: - | Suggestions |

## Public directory

| Method | Path | Access | CSRF | Limit | Parameters | Body | Success | Purpose |
|---|---|---|---|---|---|---|---|---|
| GET | `/api/v1/branches` | Public | no | public (120/min per client) | q?, district?, division?, page?, page_size? | - | 200: - | Branches |
| GET | `/api/v1/atms` | Public | no | public (120/min per client) | q?, district?, division?, page?, page_size? | - | 200: - | Atms |

## Authentication

| Method | Path | Access | CSRF | Limit | Parameters | Body | Success | Purpose |
|---|---|---|---|---|---|---|---|---|
| POST | `/api/v1/auth/login` | Public (credentials or refresh cookie) | no | login (10/min per client) | - | LoginRequest (application/json) | 200: MeOut | Login |
| POST | `/api/v1/auth/refresh` | Public (credentials or refresh cookie) | no | login (10/min per client) | - | - | 200: MeOut | Refresh |
| POST | `/api/v1/auth/logout` | Public (credentials or refresh cookie) | no | - | - | - | 200: - | Logout |
| GET | `/api/v1/auth/me` | Admin: any signed-in role | no | - | - | - | 200: MeOut | Me |

## Documents and verification

| Method | Path | Access | CSRF | Limit | Parameters | Body | Success | Purpose |
|---|---|---|---|---|---|---|---|---|
| GET | `/api/v1/documents` | Admin: viewer or higher | no | - | status?, category?, q?, flagged?, page?, page_size? | - | 200: Page_DocumentOut_ | List Documents |
| GET | `/api/v1/documents/{doc_id}` | Admin: viewer or higher | no | - | doc_id | - | 200: DocumentOut | Get Document |
| GET | `/api/v1/documents/{doc_id}/versions` | Admin: viewer or higher | no | - | doc_id | - | 200: list of VersionOut | Versions |
| GET | `/api/v1/documents/{doc_id}/versions/{version}` | Admin: viewer or higher | no | - | doc_id, version | - | 200: VersionOut | Version Text |
| GET | `/api/v1/documents/{doc_id}/versions/{version}/raw` | Admin: viewer or higher | no | - | doc_id, version | - | 200: - | Original collected file, served as an attachment (never rendered inline from our origin). |
| POST | `/api/v1/documents/{doc_id}/approve` | Admin: knowledge_admin or higher | yes | - | doc_id | ReviewAction (application/json) | 200: DocumentOut | Approve |
| POST | `/api/v1/documents/{doc_id}/reject` | Admin: knowledge_admin or higher | yes | - | doc_id | RejectAction (application/json) | 200: DocumentOut | Reject |
| POST | `/api/v1/documents/{doc_id}/archive` | Admin: knowledge_admin or higher | yes | - | doc_id | ReviewAction (application/json) | 200: DocumentOut | Archive |
| POST | `/api/v1/documents/{doc_id}/reextract` | Admin: knowledge_admin or higher | yes | - | doc_id | - | 200: DocumentOut | Re-run extraction on the stored original; a changed result becomes a new version awaiting review. |
| POST | `/api/v1/documents/{doc_id}/restore` | Admin: knowledge_admin or higher | yes | - | doc_id | - | 200: DocumentOut | Restore |
| PATCH | `/api/v1/documents/{doc_id}` | Admin: knowledge_admin or higher | yes | - | doc_id | DocumentUpdate (application/json) | 200: DocumentOut | Update |
| POST | `/api/v1/documents/upload` | Admin: knowledge_admin or higher | yes | - | - | Body_upload_api_v1_documents_upload_post (multipart/form-data) | 201: DocumentOut | Upload |

## Knowledge records and JSON

| Method | Path | Access | CSRF | Limit | Parameters | Body | Success | Purpose |
|---|---|---|---|---|---|---|---|---|
| GET | `/api/v1/knowledge/records` | Admin: viewer or higher | no | - | record_type?, status?, document_id?, page?, page_size? | - | 200: - | Records |
| GET | `/api/v1/knowledge/schema/{category}` | Admin: viewer or higher | no | - | category | - | 200: - | Schema |
| GET | `/api/v1/knowledge/export` | Admin: knowledge_admin or higher | no | - | category | - | 200: - | Export |
| POST | `/api/v1/knowledge/export/files` | Admin: knowledge_admin or higher | yes | - | - | - | 200: - | Export Files |
| POST | `/api/v1/knowledge/import` | Admin: knowledge_admin or higher | yes | - | - | Body_import_json_api_v1_knowledge_import_post (multipart/form-data) | 200: - | Import Json |

## Sources

| Method | Path | Access | CSRF | Limit | Parameters | Body | Success | Purpose |
|---|---|---|---|---|---|---|---|---|
| GET | `/api/v1/sources` | Admin: viewer or higher | no | - | - | - | 200: list of SourceOut | List Sources |
| POST | `/api/v1/sources` | Admin: knowledge_admin or higher | yes | - | - | SourceIn (application/json) | 201: SourceOut | Add Source |
| PATCH | `/api/v1/sources/{source_id}` | Admin: knowledge_admin or higher | yes | - | source_id | SourcePatch (application/json) | 200: SourceOut | Patch Source |

## Collection runs

| Method | Path | Access | CSRF | Limit | Parameters | Body | Success | Purpose |
|---|---|---|---|---|---|---|---|---|
| POST | `/api/v1/collections/run` | Admin: knowledge_admin or higher | yes | - | - | CollectionRunIn (application/json) | 202: - | Start |
| GET | `/api/v1/collections` | Admin: viewer or higher | no | - | page?, page_size? | - | 200: - | Runs |
| GET | `/api/v1/collections/{run_id}/events` | Admin: viewer or higher | no | - | run_id, outcome?, page?, page_size? | - | 200: - | Events |

## Indexing

| Method | Path | Access | CSRF | Limit | Parameters | Body | Success | Purpose |
|---|---|---|---|---|---|---|---|---|
| POST | `/api/v1/indexing/run` | Admin: knowledge_admin or higher | yes | - | - | IndexRunIn (application/json) | 202: - | Start |
| GET | `/api/v1/indexing/jobs` | Admin: viewer or higher | no | - | - | - | 200: - | Jobs |
| GET | `/api/v1/indexing/status` | Admin: viewer or higher | no | - | - | - | 200: - | Status |

## Administration and reports

| Method | Path | Access | CSRF | Limit | Parameters | Body | Success | Purpose |
|---|---|---|---|---|---|---|---|---|
| GET | `/api/v1/admin/overview` | Admin: viewer or higher | no | - | - | - | 200: - | Overview |
| GET | `/api/v1/admin/reports/quality` | Admin: viewer or higher | no | - | - | - | 200: - | Quality |
| GET | `/api/v1/admin/feedback` | Admin: viewer or higher | no | - | rating?, page?, page_size? | - | 200: - | Feedback |
| GET | `/api/v1/admin/audit` | Admin: viewer or higher | no | - | action?, actor?, date_from?, date_to?, page?, page_size? | - | 200: - | Audit Log |
| GET | `/api/v1/admin/users` | Admin: super_admin | no | - | - | - | 200: list of UserOut | Users |
| POST | `/api/v1/admin/users` | Admin: super_admin | yes | - | - | UserCreate (application/json) | 201: UserOut | Add User |
| PATCH | `/api/v1/admin/users/{user_id}` | Admin: super_admin | yes | - | user_id | UserUpdate (application/json) | 200: UserOut | Update User |

Total operations: 47.

## Schemas

- **ChatRequest**: message: string, language?: string, conversation_id?: string
- **ChatResponse**: answer: string, language: string, intent: string, citations: list of Citation, last_verified: string, refused: boolean, conversation_id: string, message_id: string, cached?: boolean, timings?: object
- **Citation**: id: integer, title: string, url: string, category: string, last_verified_at: string, publication_date?: string, excerpt: string
- **CollectionRunIn**: max_pages?: integer, full?: boolean
- **ConversationOut**: id: string, title: string, created_at: string, updated_at: string, messages?: list of HistoryMessage
- **DocumentOut**: id: string, category: string, title: string, description: string, source_url: string, source_type: string, language: string, status: string, current_version: integer, approved_version: integer, has_pending_version: boolean, publication_date: string, collected_at: string, last_verified_at: string, verified_by: string, rejection_reason: string, flags: object, extraction_status?: string, chunk_count?: integer, record_count?: integer
- **DocumentUpdate**: title?: string, category?: string, description?: string, publication_date?: string, text?: string
- **FeedbackRequest**: message_id: string, rating: string, comment?: string
- **HistoryMessage**: id: string, role: string, content: string, language: string, intent: string, citations?: list of -, created_at: string
- **IndexRunIn**: kind?: string
- **LoginRequest**: username: string, password: string
- **MeOut**: id: string, username: string, role: string, csrf_required?: boolean
- **Page_DocumentOut_**: items: list of DocumentOut, total: integer, page: integer, page_size: integer
- **RejectAction**: reason: string
- **ReviewAction**: note?: string
- **SourceIn**: url: string, category_hint?: string
- **SourceOut**: id: string, url: string, host: string, category_hint: string, enabled: boolean, created_at: string
- **SourcePatch**: enabled?: boolean, category_hint?: string
- **UserCreate**: username: string, password: string, role: string
- **UserOut**: id: string, username: string, role: string, is_active: boolean, created_at: string, last_login_at: string, locked: boolean
- **UserUpdate**: role?: string, is_active?: boolean, password?: string
- **VersionOut**: version: integer, content_hash: string, raw_path: string, extraction_status: string, extraction_error: string, created_at: string, char_count: integer, text?: string
