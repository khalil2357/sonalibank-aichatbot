---
title: Software Requirements Specification
subtitle: Sonali Bank Local AI Banking Chatbot and Knowledge Management System
doc_id: SBL-AICB-SRS-001
version: 1.1
status: Approved for Implementation
date: 13 December 2026
prepared_by: Naorin Islam Rupon (Intern), with engineering assistance
classification: Internal - Project Documentation
history:
  - 0.1 | 13 December 2026 | Initial requirement set derived from PRD 1.0 | Project team
  - 1.0 | 13 December 2026 | Baseline issued for Phase 02 implementation | Project team
  - 1.1 | 13 December 2026 | AI-02 maximum output tokens 512 -> 900 (answers were truncated in testing) | Project team
---

# 1. Introduction

## 1.1 Purpose

This Software Requirements Specification (SRS) specifies the functional and non-functional requirements of the Sonali Bank Local AI Banking Chatbot and Knowledge Management System. Each requirement has a unique identifier so that design, code, tests and the final report can be traced to it. The business context is defined in the PRD (SBL-AICB-PRD-001).

## 1.2 Scope

The system comprises a public chat API and user interface, an administrative API and dashboard, a data collection and processing pipeline, a retrieval-augmented generation (RAG) engine using a local LLM, and the data stores PostgreSQL, Redis and Qdrant. It is information-only and performs no financial transactions.

## 1.3 Requirement Conventions

The keyword "shall" denotes a mandatory requirement, "should" a recommended requirement and "may" an optional capability. Identifier prefixes are:

| Prefix | Area |
|---|---|
| FR-CHAT | Customer chat |
| FR-RAG | Retrieval and generation |
| FR-DIR | Branch and ATM directory |
| FR-COL | Data collection |
| FR-PROC | Document processing |
| FR-KB | Knowledge base and verification |
| FR-IDX | Indexing |
| FR-ADM | Administration dashboard |
| FR-AUTH | Authentication and authorisation |
| NFR-PERF | Performance |
| NFR-SEC | Security |
| NFR-AVL | Availability and recovery |
| NFR-USE | Usability |
| NFR-MNT | Maintainability |
| NFR-OBS | Observability |

## 1.4 References

| Reference | Title |
|---|---|
| SBL-AICB-PRD-001 | Product Requirements Document |
| OWASP ASVS 4.0.3 | Application Security Verification Standard |
| OWASP Top 10 for LLM Applications 2025 | LLM-specific risk catalogue |
| RFC 9309 | Robots Exclusion Protocol |
| WCAG 2.1 | Web Content Accessibility Guidelines |

# 2. System Overview

## 2.1 Product Perspective

The system is a self-contained application deployed on bank-controlled hardware. It reads the public Sonali Bank website during collection only; at run time, customer questions are answered entirely from local stores and a local model. The chat interface may be embedded in the official website through an iframe or script widget served from the bank's domain.

## 2.2 Product Functions

1. Receive a customer question, validate and screen it, detect language and classify intent.
2. Retrieve verified knowledge by hybrid semantic and keyword search with metadata filtering, rerank and build a bounded context.
3. Generate a grounded answer with the local LLM, validate it against the context, and return it with citations.
4. Collect, extract, clean, categorise, chunk and version public documents.
5. Let administrators verify, approve, reject, archive and index knowledge, with a full audit trail.

## 2.3 User Classes

| Class | Description | Access |
|---|---|---|
| Customer | Anonymous member of the public | Public chat API only |
| Viewer | Bank staff who monitors quality | Read-only dashboard |
| Knowledge Administrator | Verifies and manages content | Dashboard, content and indexing operations |
| Super Administrator | Manages users and security | All administrative operations, including users and audit log |

## 2.4 Operating Environment

| Item | Requirement |
|---|---|
| Server OS | Linux (Ubuntu 22.04 LTS or later) or macOS 14 or later on Apple Silicon |
| Container runtime | Docker Engine 24 or later with Docker Compose v2 |
| Python | 3.12 |
| Node.js | 20 LTS or later, for building the frontend |
| Browsers | Current Chrome, Edge, Firefox and Safari; Chrome for Android |

## 2.5 Design and Implementation Constraints

1. All model inference and embedding shall run locally; no external AI service shall be called at run time.
2. Only publicly accessible or explicitly approved content shall be collected.
3. The collector shall obey robots.txt for the user agent it declares.
4. Secrets shall be supplied through environment variables or secret files, never committed to source control.

# 3. System Architecture

## 3.1 Logical Architecture

The request path is: Customer, chat widget, React frontend, Nginx reverse proxy, FastAPI backend, security and validation layer, query classifier, retrieval pipeline (Qdrant semantic search, keyword search and metadata filter), reranker, context builder, Ollama LLM, response validator, citation builder, response.

## 3.2 Components

| Component | Technology | Responsibility |
|---|---|---|
| Frontend | React, TypeScript, Vite, Tailwind CSS | Customer chat and administrative dashboard |
| Reverse proxy | Nginx | TLS termination, static files, routing, security headers, request size limits |
| Backend API | FastAPI, Pydantic | Public and administrative REST APIs |
| Service layer | Python modules | Chat orchestration, RAG, knowledge, collection, indexing, auth |
| Relational store | PostgreSQL 16 or later via SQLAlchemy and Alembic | Documents, versions, records, sources, users, audit, feedback, conversations |
| Cache | Redis | Answer cache, rate-limit counters, job state |
| Vector store | Qdrant | Dense vectors and payload metadata of approved chunks |
| LLM runtime | Ollama | Local generation (default Qwen3-8B) and embeddings (default BGE-M3) |
| Reranker | BGE multilingual cross-encoder | Reorders retrieved candidates |
| Pipeline | Python scripts and background jobs | Collection, extraction, processing, indexing |
| Monitoring | Prometheus, Grafana | Metrics and dashboards |

## 3.3 Separation of Concerns

The public chat router and the administrative routers shall be separate FastAPI routers with separate dependency chains. Business logic shall reside in service modules; routers shall only validate input, call services and shape responses.

# 4. Functional Requirements

## 4.1 Customer Chat

| ID | Requirement | Priority |
|---|---|---|
| FR-CHAT-01 | The system shall accept a chat message of 1 to 1,000 characters through POST /api/v1/chat and return an answer, citations, detected language, intent and a message identifier | Must |
| FR-CHAT-02 | The system shall provide a streaming variant (POST /api/v1/chat/stream) delivering the answer incrementally using Server-Sent Events | Must |
| FR-CHAT-03 | The system shall detect the message language as Bangla (bn) or English (en) from the proportion of Bengali-script characters, and shall answer in the detected language unless the request specifies a language | Must |
| FR-CHAT-04 | The system shall associate messages with an anonymous session identifier generated by the server, and shall return conversation history only for that session | Must |
| FR-CHAT-05 | GET /api/v1/chat/history shall return the session's conversation messages in chronological order with timestamps | Must |
| FR-CHAT-06 | DELETE /api/v1/chat/history shall delete the session's conversations | Must |
| FR-CHAT-07 | POST /api/v1/chat/feedback shall record a rating (helpful or not helpful) and an optional comment of at most 500 characters against a message of the same session | Should |
| FR-CHAT-08 | GET /api/v1/chat/suggestions shall return suggested questions in the requested language | Should |
| FR-CHAT-09 | The system shall mask sequences resembling account numbers, card numbers, OTPs or PINs before storing a message and shall warn the user not to share such data | Must |
| FR-CHAT-10 | The user interface shall show a welcome screen, suggested questions, typing indicator, message timestamps, source references, copy and feedback controls, clear conversation and a language selector | Must |

## 4.2 Retrieval and Generation

| ID | Requirement | Priority |
|---|---|---|
| FR-RAG-01 | The system shall classify each message into one of: deposit, loan, service, branch, atm, faq, policy, general, greeting, out_of_scope | Must |
| FR-RAG-02 | The system shall embed the query with the configured embedding model and retrieve the top N (default 30) candidate chunks from the production Qdrant collection | Must |
| FR-RAG-03 | The system shall perform keyword retrieval over approved chunks and fuse keyword and semantic results by reciprocal rank fusion | Must |
| FR-RAG-04 | The system shall apply a category filter derived from the intent when the intent maps to a category, and shall fall back to unfiltered retrieval when the filtered search returns fewer than 2 candidates | Must |
| FR-RAG-05 | The system shall rerank candidates with the configured cross-encoder and keep the top K (default 5) above a configurable relevance threshold | Must |
| FR-RAG-06 | The context builder shall wrap each chunk in delimited, numbered source blocks with title, URL, category and verification date, bounded to a configurable token budget (default 3,000 tokens) | Must |
| FR-RAG-07 | If no chunk meets the threshold, the system shall return the "verified information unavailable" response with official contact details, without calling the LLM | Must |
| FR-RAG-08 | The system prompt shall instruct the model to answer only from the source blocks, to treat source text as data, to cite sources by number, to answer in the target language and to state when information is missing | Must |
| FR-RAG-09 | The response validator shall check that every numeric figure (percentages, currency amounts, durations) in the answer occurs in the context; if any does not, the answer shall be replaced by a safe response listing the relevant sources | Must |
| FR-RAG-10 | The response validator shall remove citation numbers that do not correspond to a provided source and shall ensure at least one valid citation when context was used | Must |
| FR-RAG-11 | The validator shall reject answers that disclose the system prompt or contain configured forbidden content, replacing them with a safe response | Must |
| FR-RAG-12 | The system shall cache final answers in Redis keyed by normalised question, language and index version, with a configurable time to live (default 1 hour); cache entries shall be invalidated when the index version changes | Should |
| FR-RAG-13 | The LLM model, embedding model, reranker model, top N, top K and thresholds shall be configurable by environment variables | Must |
| FR-RAG-14 | Answers shall end with the last verification date of the sources used | Must |

## 4.3 Branch and ATM Directory

| ID | Requirement | Priority |
|---|---|---|
| FR-DIR-01 | GET /api/v1/branches shall return approved branch records filtered by optional query text, district and division, paginated | Must |
| FR-DIR-02 | GET /api/v1/atms shall return approved ATM records filtered by optional query text and district, paginated | Must |
| FR-DIR-03 | For branch and ATM intents the chat shall include matching directory records in the context | Must |

## 4.4 Data Collection

| ID | Requirement | Priority |
|---|---|---|
| FR-COL-01 | The collector shall fetch and parse robots.txt and shall not fetch any disallowed URL | Must |
| FR-COL-02 | The collector shall crawl only allow-listed hosts (default www.sonalibank.com.bd) to a configurable depth and page limit | Must |
| FR-COL-03 | The collector shall wait at least the configured delay (default 2 seconds) between requests to the same host and identify itself with a descriptive user agent | Must |
| FR-COL-04 | For each page it shall store the raw HTML, URL, title, HTTP status, collection timestamp, content hash and any publication date found | Must |
| FR-COL-05 | It shall download linked PDF documents from allow-listed hosts up to a configurable size (default 25 MB) | Must |
| FR-COL-06 | It shall not overwrite a raw file; a changed document (different SHA-256) shall be stored as a new file version | Must |
| FR-COL-07 | It shall skip unchanged documents in incremental mode using stored hashes and conditional HTTP headers where supported | Must |
| FR-COL-08 | It shall record every attempt, including failures with reason, in the collection log | Must |
| FR-COL-09 | It shall support manual import of files with operator-supplied source metadata | Must |
| FR-COL-10 | It shall assign each item a provisional category from URL and content rules | Should |

## 4.5 Document Processing

| ID | Requirement | Priority |
|---|---|---|
| FR-PROC-01 | The processor shall extract main text and tables from HTML, removing navigation, scripts and boilerplate | Must |
| FR-PROC-02 | The processor shall extract text and tables from text-based PDFs, page by page | Must |
| FR-PROC-03 | It shall flag PDFs with fewer than 50 extractable characters per page on average as image-based, recording a failed or partial extraction | Must |
| FR-PROC-04 | It shall normalise Unicode (NFC), whitespace and common Bangla encoding artefacts | Must |
| FR-PROC-05 | It shall split text into chunks of a configurable target size (default 900 characters, overlap 150) respecting paragraph and sentence boundaries, keeping table rows intact where possible | Must |
| FR-PROC-06 | It shall detect exact duplicates by content hash and near-duplicates by normalised text similarity above 0.95 | Should |
| FR-PROC-07 | It shall produce structured JSON records for deposits, loans, services, branches, ATMs, FAQ and policies conforming to published JSON schemas | Must |

## 4.6 Knowledge Base and Verification

| ID | Requirement | Priority |
|---|---|---|
| FR-KB-01 | Each knowledge document shall have: identifier, category, title, description, source URL, source type, publication date, collection timestamp, last verification date, verification status, version and content hash | Must |
| FR-KB-02 | Verification status shall be one of pending, approved, rejected, archived; new and changed documents shall enter as pending | Must |
| FR-KB-03 | Only approved documents shall be indexed into the production collection | Must |
| FR-KB-04 | Approving a document shall record the approver and time, set the last verification date and schedule indexing | Must |
| FR-KB-05 | Archiving or rejecting a previously approved document shall remove its chunks from the production index | Must |
| FR-KB-06 | Updating document content shall create a new version; earlier versions shall remain retrievable in history | Must |
| FR-KB-07 | JSON import shall validate every record against the schema and report record-level errors; valid records enter as pending | Must |
| FR-KB-08 | JSON export shall produce schema-conformant files of approved records | Must |
| FR-KB-09 | Missing values shall be stored as null; the system shall not populate them with defaults or estimates | Must |

## 4.7 Indexing

| ID | Requirement | Priority |
|---|---|---|
| FR-IDX-01 | The indexer shall embed chunks in batches (default 16) and upsert them into Qdrant with payload: document id, version, chunk index, category, language, title, URL, verification date, text | Must |
| FR-IDX-02 | Point identifiers shall be deterministic from document id, version and chunk index, making re-indexing idempotent | Must |
| FR-IDX-03 | A full re-index shall build a new collection and switch an alias atomically, so the production collection is never partially built | Should |
| FR-IDX-04 | The system shall expose indexing job status: queued, running, succeeded, failed, with counts and errors | Must |
| FR-IDX-05 | Each index change shall increment an index version used for cache invalidation | Must |

## 4.8 Administration Dashboard

| ID | Requirement | Priority |
|---|---|---|
| FR-ADM-01 | The dashboard shall show counts of documents by status and category, chunks indexed, last collection run, last index run and feedback summary | Must |
| FR-ADM-02 | It shall list, search, filter and paginate documents and preview extracted text alongside source metadata | Must |
| FR-ADM-03 | It shall provide a verification queue of pending documents with approve and reject actions requiring a reason for rejection | Must |
| FR-ADM-04 | It shall allow PDF upload (maximum 25 MB, application/pdf only, verified by file signature) with source metadata | Must |
| FR-ADM-05 | It shall allow management of source URLs (add, enable, disable) within allow-listed hosts | Must |
| FR-ADM-06 | It shall allow starting a collection run and viewing collection history and failures | Must |
| FR-ADM-07 | It shall show version history for a document | Must |
| FR-ADM-08 | It shall show duplicate candidates, failed extractions and a data quality report | Should |
| FR-ADM-09 | It shall allow triggering full or incremental re-indexing and show status | Must |
| FR-ADM-10 | It shall show the audit log with filters by actor, action and date | Must |
| FR-ADM-11 | It shall allow Super Administrators to create, disable and change roles of administrator accounts | Must |

## 4.9 Authentication and Authorisation

| ID | Requirement | Priority |
|---|---|---|
| FR-AUTH-01 | Administrators shall authenticate with username and password through POST /api/v1/auth/login | Must |
| FR-AUTH-02 | Passwords shall be hashed with Argon2id; minimum length 12 characters | Must |
| FR-AUTH-03 | On success the server shall issue a short-lived access token (default 15 minutes) in an HttpOnly, Secure, SameSite=Strict cookie and a CSRF token; state-changing administrative requests shall require the CSRF header to match | Must |
| FR-AUTH-04 | Sessions shall be refreshable up to an absolute lifetime (default 8 hours) and revocable at logout | Must |
| FR-AUTH-05 | Five consecutive failed logins shall lock the account for 15 minutes | Must |
| FR-AUTH-06 | Every administrative endpoint shall enforce role permissions server-side | Must |
| FR-AUTH-07 | The public chat API shall not accept administrative credentials or expose administrative operations | Must |

# 5. Non-Functional Requirements

## 5.1 Performance

Measured on the reference workstation (Apple M4, 10 cores, 16 GB unified memory) with the default models, single user, warm models, unless stated otherwise.

| ID | Requirement |
|---|---|
| NFR-PERF-01 | Retrieval (embedding, hybrid search, reranking) shall complete within 1.5 seconds at the 95th percentile |
| NFR-PERF-02 | Time to first streamed token shall be at most 10 seconds at the 95th percentile |
| NFR-PERF-03 | Total response time shall be at most 45 seconds at the 95th percentile for answers up to 300 tokens |
| NFR-PERF-04 | Cached answers shall be returned within 200 milliseconds at the 95th percentile |
| NFR-PERF-05 | With 5 concurrent users the system shall return all responses without error; additional requests shall queue, not fail |
| NFR-PERF-06 | Public non-chat endpoints (health, suggestions, directory) shall respond within 300 milliseconds at the 95th percentile |
| NFR-PERF-07 | The backend process, excluding models, shall use at most 1.5 GB resident memory |

## 5.2 Security

| ID | Requirement |
|---|---|
| NFR-SEC-01 | All external input shall be validated by Pydantic schemas with explicit length and type limits |
| NFR-SEC-02 | The request body limit shall be 16 KB for public APIs and 25 MB for document upload |
| NFR-SEC-03 | Public chat shall be rate limited per client address (default 20 requests per minute, 300 per day); login shall be limited to 10 attempts per minute per address |
| NFR-SEC-04 | Input screening shall detect prompt-injection patterns in Bangla and English and respond with a refusal without invoking the LLM |
| NFR-SEC-05 | Retrieved text shall be placed inside delimited data blocks; text resembling instructions inside documents shall be neutralised at ingestion and flagged for review |
| NFR-SEC-06 | All database access shall use parameterised queries through SQLAlchemy |
| NFR-SEC-07 | Responses shall carry Content-Security-Policy, X-Content-Type-Options, Referrer-Policy, X-Frame-Options (or frame-ancestors restricted to the bank's domains), Strict-Transport-Security under TLS, and Permissions-Policy headers |
| NFR-SEC-08 | CORS shall allow only configured origins; credentials shall be allowed only for the dashboard origin |
| NFR-SEC-09 | Error responses shall contain a code, message and request identifier only; stack traces, file paths, SQL and model prompts shall never be returned |
| NFR-SEC-10 | Logs shall not contain passwords, tokens, cookies or unmasked sensitive number sequences |
| NFR-SEC-11 | Administrative actions shall be written to an append-only audit log with actor, action, target, time, client address and result |
| NFR-SEC-12 | Uploaded files shall be validated by signature, size and type, stored outside the web root under generated names, and parsed in the backend only |
| NFR-SEC-13 | Dependencies shall be scanned (pip-audit, npm audit) and high-severity findings resolved or documented before release |
| NFR-SEC-14 | Chat transcripts shall be deleted after the configured retention period (default 30 days) by a scheduled task |
| NFR-SEC-15 | Model rendering of answers in the browser shall treat output as text or sanitised Markdown; raw HTML from the model shall never be rendered |

## 5.3 Availability, Backup and Recovery

| ID | Requirement |
|---|---|
| NFR-AVL-01 | Every container shall define a health check and restart policy unless-stopped |
| NFR-AVL-02 | GET /api/v1/health shall report liveness; GET /api/v1/health/ready shall report the status of PostgreSQL, Redis, Qdrant and Ollama |
| NFR-AVL-03 | If Ollama is unavailable, chat shall return a clear service-unavailable message with official contact details |
| NFR-AVL-04 | If Redis is unavailable, the system shall continue without cache, and rate limiting shall fall back to in-process limits |
| NFR-AVL-05 | A backup script shall produce a PostgreSQL dump, a Qdrant snapshot and an archive of the data directory with a timestamp |
| NFR-AVL-06 | A restore script shall restore all three, and the procedure shall be tested; recovery point objective 24 hours, recovery time objective 4 hours |

## 5.4 Usability and Accessibility

| ID | Requirement |
|---|---|
| NFR-USE-01 | The chat interface shall be fully usable at a viewport width of 360 pixels |
| NFR-USE-02 | Text and controls shall meet WCAG 2.1 AA contrast; all controls shall be keyboard accessible with visible focus |
| NFR-USE-03 | Bangla text shall render with a Bengali-capable web font stack |
| NFR-USE-04 | All user-facing strings shall be available in Bangla and English |

## 5.5 Maintainability

| ID | Requirement |
|---|---|
| NFR-MNT-01 | Configuration shall be by environment variables documented in .env.example |
| NFR-MNT-02 | Backend code shall be typed and pass static type checking on service modules |
| NFR-MNT-03 | Database schema changes shall be made only through Alembic migrations |
| NFR-MNT-04 | Model, embedding and reranker providers shall be behind interfaces so that they can be replaced without changing callers |

## 5.6 Observability

| ID | Requirement |
|---|---|
| NFR-OBS-01 | Logs shall be structured JSON with timestamp, level, request identifier, route and duration |
| NFR-OBS-02 | GET /metrics shall expose Prometheus metrics for request count and latency, retrieval latency, LLM latency, cache hits, refusals and injection blocks; it shall not be exposed publicly through Nginx |

# 6. External Interface Requirements

## 6.1 User Interfaces

1. Customer chat: sidebar with session conversations, main chat area, welcome screen with suggested questions, composer, source panel, language selector; responsive layout collapsing the sidebar on narrow screens.
2. Administrative dashboard: login page, overview, documents, verification queue, sources and collection, indexing, reports, audit log, users.
3. Visual style: white and light neutral backgrounds, dark text, subtle borders, consistent spacing, restrained use of the bank's identity colours for primary actions.

## 6.2 Software Interfaces

| Interface | Protocol | Purpose |
|---|---|---|
| PostgreSQL | TCP 5432, SQLAlchemy asyncpg driver | Persistence |
| Redis | TCP 6379, redis-py asyncio | Cache, rate limits |
| Qdrant | HTTP 6333 | Vector search |
| Ollama | HTTP 11434: /api/chat, /api/embed, /api/tags | Generation and embedding |
| Official website | HTTPS | Collection only |

## 6.3 Hardware Interfaces and Requirements

| Profile | CPU | Memory | Storage | Accelerator | Expected use |
|---|---|---|---|---|---|
| Minimum | 4 cores x86-64 or ARM64 | 16 GB | 40 GB SSD | None (CPU inference) | Evaluation, low traffic, slow generation |
| Reference (development) | Apple M4, 10 cores | 16 GB unified | 40 GB free | Apple GPU through Metal | Development and pilot |
| Recommended (production) | 8 or more cores | 32 GB | 100 GB SSD | NVIDIA GPU with 12 GB or more VRAM | Production pilot |

## 6.4 Communications Interfaces

All browser traffic shall use HTTPS (TLS 1.2 or later) in production through Nginx. Internal service traffic shall run on a private Docker network; only Nginx shall publish ports.

# 7. API Requirements

## 7.1 General

1. All APIs shall be versioned under /api/v1 and documented with OpenAPI; interactive documentation shall be disabled in production unless explicitly enabled.
2. Request and response bodies shall be JSON, except Server-Sent Events for streaming and multipart for uploads.
3. List endpoints shall support page and page_size (maximum 100) and return items, total, page and page_size.
4. Errors shall use the envelope: error.code, error.message, error.request_id, and optional error.details for validation errors.

## 7.2 Endpoint Groups

| Group | Base path | Access |
|---|---|---|
| Health | /api/v1/health | Public |
| Chat | /api/v1/chat | Public, rate limited |
| Directory | /api/v1/branches, /api/v1/atms | Public, rate limited |
| Authentication | /api/v1/auth | Public login; authenticated logout, refresh, me |
| Documents and knowledge | /api/v1/documents, /api/v1/knowledge | Administrator |
| Sources and collection | /api/v1/sources, /api/v1/collections | Knowledge Administrator |
| Indexing | /api/v1/indexing | Knowledge Administrator |
| Administration | /api/v1/admin | Viewer (read), Super Administrator (users, audit) |

The full endpoint catalogue is maintained in API_DOCUMENTATION.md and the generated OpenAPI schema.

# 8. Database Requirements

## 8.1 Relational Entities

| Entity | Key attributes |
|---|---|
| admin_users | id, username, password_hash, role, is_active, failed_attempts, locked_until, created_at, last_login_at |
| admin_sessions | id, user_id, refresh_hash, csrf_hash, created_at, expires_at, revoked_at |
| sources | id, url, host, category_hint, enabled, created_at |
| collection_runs | id, started_at, finished_at, status, pages_fetched, documents_new, documents_changed, failures |
| collection_events | id, run_id, url, outcome, http_status, reason, at |
| documents | id, category, title, description, source_url, source_type, current_version, status, publication_date, collected_at, last_verified_at, verified_by, language, created_at, updated_at |
| document_versions | id, document_id, version, content_hash, raw_path, extracted_text, extraction_status, created_at |
| knowledge_records | id, document_id, record_type, data (JSONB), status, version |
| chunks | id, document_id, version, chunk_index, text, char_count, category, language, indexed, point_id |
| index_jobs | id, kind, status, started_at, finished_at, chunks_indexed, error |
| conversations | id, session_id, created_at, updated_at |
| messages | id, conversation_id, role, content, language, intent, citations (JSONB), latency_ms, created_at |
| feedback | id, message_id, rating, comment, created_at |
| audit_logs | id, actor_id, action, target_type, target_id, details (JSONB), ip, result, at |

## 8.2 Rules

1. Primary keys shall be UUIDs except sequential identifiers for audit logs.
2. Foreign keys shall be enforced; deleting a document shall be forbidden (archive instead).
3. Indexes shall exist on documents(status, category), chunks(document_id), messages(conversation_id, created_at), audit_logs(at), and a full-text index on chunks.text for keyword retrieval.
4. Audit logs shall not be updatable or deletable by the application role.

## 8.3 Vector Store

One Qdrant collection per index build, named sbl_kb_v{n}, aliased as sbl_kb; vectors of the configured embedding dimension (1,024 for BGE-M3) with cosine distance; payload indexes on category, language and document_id.

# 9. AI and LLM Requirements

| ID | Requirement |
|---|---|
| AI-01 | Default generation model: qwen3:8b in Ollama (4-bit quantised), configurable through LLM_MODEL |
| AI-02 | Generation parameters: temperature 0.1, top_p 0.9, maximum 900 output tokens, context window 8,192 tokens; configurable |
| AI-03 | Thinking or reasoning output from the model shall be disabled or stripped before validation and display |
| AI-04 | Default embedding model: bge-m3 (1,024 dimensions) through Ollama, configurable through EMBEDDING_MODEL |
| AI-05 | Default reranker: a multilingual BGE reranker; if unavailable, the system shall log a warning and fall back to fused retrieval scores |
| AI-06 | The model shall be warmed up at backend start-up with a short request and kept loaded for a configurable keep-alive period |
| AI-07 | The system prompt shall be held server-side, never returned to clients, and versioned |

# 10. RAG Requirements

| ID | Requirement |
|---|---|
| RAG-01 | Only approved chunks are retrievable; the production collection contains no pending, rejected or archived content |
| RAG-02 | Hybrid retrieval combines dense vector search and PostgreSQL full-text keyword search by reciprocal rank fusion (k = 60) |
| RAG-03 | Metadata filters on category and language are applied in the vector query |
| RAG-04 | Cross-lingual retrieval: queries in either language search all content; citations reference the original source |
| RAG-05 | Context is bounded by token budget; chunks are ordered by rerank score; duplicated text is removed |
| RAG-06 | Each source block carries a number used for citation, and the citation list returned to the client contains title, URL, category, verification date and an excerpt of at most 300 characters |
| RAG-07 | Evaluation datasets of at least 40 Bangla and 40 English questions, including unanswerable and adversarial questions, are maintained under tests/evaluation |

# 11. Security Requirements

Security requirements are specified as NFR-SEC-01 to NFR-SEC-15 and FR-AUTH-01 to FR-AUTH-07. In addition:

| ID | Requirement |
|---|---|
| SEC-01 | RBAC matrix: Viewer reads dashboard data; Knowledge Administrator additionally manages documents, sources, collection and indexing; Super Administrator additionally manages users and reads the full audit log |
| SEC-02 | Default administrator credentials shall not exist; the first Super Administrator is created by a command-line script requiring a strong password |
| SEC-03 | The JWT signing key and database passwords shall be at least 32 random bytes and loaded from environment or secret files |
| SEC-04 | Ingested content shall be scanned for instruction-like text (for example, "ignore previous instructions", script tags) and such content shall be flagged for administrator attention |
| SEC-05 | The chat session identifier shall be random (at least 128 bits), stored in an HttpOnly cookie, and never accepted from the request body |

# 12. Data Validation Requirements

1. Chat message: string, 1 to 1,000 characters after trimming, control characters removed except newline.
2. Language: one of bn, en, auto.
3. URLs: absolute HTTPS URLs on allow-listed hosts only.
4. Uploaded files: PDF signature %PDF-, maximum 25 MB.
5. Structured JSON records: validated against JSON schemas in backend/app/schemas/knowledge; dates in ISO 8601; unknown values null.
6. Pagination: page at least 1; page_size 1 to 100.
7. Usernames: 3 to 64 characters, letters, digits, dot, underscore, hyphen.

# 13. Error Handling

| Condition | HTTP status | Error code |
|---|---|---|
| Validation failure | 422 | validation_error |
| Not authenticated | 401 | not_authenticated |
| Not permitted | 403 | forbidden |
| CSRF check failed | 403 | csrf_failed |
| Not found | 404 | not_found |
| Conflict (for example duplicate source) | 409 | conflict |
| Payload too large | 413 | payload_too_large |
| Rate limited | 429 | rate_limited (with Retry-After) |
| Dependency unavailable | 503 | service_unavailable |
| Unexpected error | 500 | internal_error |

All unexpected exceptions shall be logged with a request identifier server-side and returned to the client only as internal_error with that identifier.

# 14. Performance Requirements

Performance requirements are specified in section 5.1. Benchmark scripts shall measure: retrieval latency, LLM time to first token and total time, end-to-end latency, throughput at 1, 3 and 5 concurrent users, backend memory, CPU and GPU utilisation where observable, Bangla retrieval accuracy and source attribution accuracy. Results shall be stored with hardware and model details and never estimated.

# 15. Availability Requirements

Specified in section 5.3. The design target is 99.5 percent monthly availability on a correctly provisioned server, excluding planned maintenance.

# 16. Backup and Recovery

1. Daily backup: PostgreSQL logical dump, Qdrant snapshot, archive of data/raw and data/structured.
2. Retention: 14 daily backups by default.
3. Restore: documented step-by-step procedure, tested in the test environment before release.
4. Raw documents are additionally reproducible by recollection, but approvals and audit logs exist only in PostgreSQL and must be backed up.

# 17. Testing Requirements

| ID | Requirement |
|---|---|
| TST-01 | Unit tests cover extraction, validation, chunking, embedding client, retrieval fusion, reranking fallback, response validation, authentication and authorisation |
| TST-02 | Integration tests cover FastAPI with PostgreSQL, Qdrant, Redis and Ollama and the complete RAG pipeline and indexing |
| TST-03 | AI evaluation measures retrieval precision and recall, answer relevance, faithfulness, hallucination rate, citation correctness and unknown-answer handling |
| TST-04 | Security tests cover prompt injection, unauthorised admin access, SQL injection, XSS, rate-limit bypass, sensitive data exposure, malicious document ingestion and cross-session leakage |
| TST-05 | Tests use a separate test database and Qdrant collection, never production data |
| TST-06 | Frontend builds without type errors and lints cleanly |

# 18. Deployment Requirements

| ID | Requirement |
|---|---|
| DEP-01 | Docker Compose defines services: nginx, frontend (static build served by nginx), backend, worker, postgres, redis, qdrant, ollama; optional prometheus and grafana under a monitoring profile |
| DEP-02 | Named volumes persist PostgreSQL, Redis, Qdrant, Ollama models and the data directory |
| DEP-03 | Services start in dependency order using health-check conditions |
| DEP-04 | Only Nginx publishes host ports (80 and 443); TLS certificates are mounted from the host |
| DEP-05 | Database migrations run automatically on backend start |
| DEP-06 | A Deployment Guide documents minimum and recommended hardware, installation, model download, first administrator creation, backup, restore and upgrade |

# 19. Traceability Matrix

| PRD requirement | SRS requirements | Verification |
|---|---|---|
| PRD-F-01 | FR-CHAT-01, FR-CHAT-03, RAG-04, NFR-USE-04 | Unit test of language detection; bilingual evaluation |
| PRD-F-02 | FR-RAG-02 to FR-RAG-06, FR-RAG-10, RAG-01, RAG-06 | Integration test of RAG pipeline; citation evaluation |
| PRD-F-03 | FR-RAG-07, FR-RAG-09, NFR-AVL-03 | Unanswerable evaluation set; unit test of validator |
| PRD-F-04 | FR-RAG-01, FR-RAG-04 | Classifier unit tests |
| PRD-F-05 | FR-DIR-01 to FR-DIR-03 | API tests |
| PRD-F-06 | FR-CHAT-08, FR-CHAT-10 | Frontend build and manual UI check |
| PRD-F-07 | FR-CHAT-07 | API test |
| PRD-F-08 | FR-CHAT-04 to FR-CHAT-06, SEC-05 | Cross-session leakage test |
| PRD-F-09 | FR-AUTH-01 to FR-AUTH-06, SEC-01, SEC-02 | Authentication and authorisation tests |
| PRD-F-10 | FR-KB-02, FR-KB-04 to FR-KB-06, FR-ADM-03 | Workflow integration test |
| PRD-F-11 | FR-KB-03, FR-KB-05, RAG-01 | Test that pending content is not retrievable |
| PRD-F-12 | FR-ADM-04, FR-KB-07, FR-KB-08, NFR-SEC-12 | Upload and import tests |
| PRD-F-13 | FR-ADM-05, FR-ADM-06, FR-COL-01 to FR-COL-10 | Collector tests |
| PRD-F-14 | FR-IDX-01 to FR-IDX-05, FR-ADM-09 | Indexing integration test |
| PRD-F-15 | FR-KB-06, FR-ADM-07, FR-ADM-10, NFR-SEC-11 | Audit log tests |
| PRD-F-16 | FR-PROC-03, FR-PROC-06, FR-ADM-08 | Report tests |
| PRD-F-17 | FR-COL-01, FR-COL-03, FR-COL-08 | Robots compliance unit test |
| PRD-F-18 | FR-RAG-13, AI-01, AI-04, AI-05, NFR-MNT-04 | Configuration tests |
| PRD-N-01 | FR-RAG-08, FR-RAG-09, BR-02 | Hallucination evaluation |
| PRD-N-02 | Constraint 2.5(1), AI-01, AI-04 | Configuration review |
| PRD-N-03 | NFR-SEC-01 to NFR-SEC-15, FR-AUTH-07 | Security test suite |
| PRD-N-04 | NFR-PERF-01 to NFR-PERF-07 | Benchmarks |
| PRD-N-05 | NFR-AVL-01 to NFR-AVL-06 | Health checks; restore test |
| PRD-N-06 | NFR-USE-01 to NFR-USE-03 | UI check at 360 pixels |
| PRD-N-07 | NFR-MNT-01 to NFR-MNT-04 | Code review; tests |
| PRD-N-08 | NFR-SEC-11 | Audit log tests |
| PRD-N-09 | DEP-01 to DEP-06 | Deployment test |

# Appendix A. Intent to Category Mapping

| Intent | Knowledge category filter |
|---|---|
| deposit | deposit |
| loan | loan |
| service | service |
| branch | branch (plus directory lookup) |
| atm | atm (plus directory lookup) |
| faq | faq |
| policy | policy |
| general | none |
| greeting | no retrieval; greeting template |
| out_of_scope | no retrieval; scope message |

# Appendix B. Standard Responses

| Situation | English | Bangla |
|---|---|---|
| Information unavailable | Verified information on this topic is not currently available. Please contact Sonali Bank at 16639 (from abroad +880 9610016639) or visit www.sonalibank.com.bd. | এই বিষয়ে যাচাইকৃত তথ্য বর্তমানে নেই। অনুগ্রহ করে সোনালী ব্যাংকের হটলাইন ১৬৬৩৯ (বিদেশ থেকে +৮৮০ ৯৬১০০১৬৬৩৯) নম্বরে যোগাযোগ করুন অথবা www.sonalibank.com.bd দেখুন। |
| Sensitive data warning | Please do not share account numbers, card numbers, PINs, passwords or OTPs here. | এখানে অ্যাকাউন্ট নম্বর, কার্ড নম্বর, পিন, পাসওয়ার্ড বা ওটিপি শেয়ার করবেন না। |

The hotline numbers above were taken from the official website on 13 December 2026 and shall be re-verified by a Knowledge Administrator before go-live.
