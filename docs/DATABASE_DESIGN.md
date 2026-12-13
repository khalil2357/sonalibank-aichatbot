---
title: Database Design
subtitle: Sonali Bank Local AI Banking Chatbot and Knowledge Management System
doc_id: SBL-AICB-DB-001
version: 1.1
status: Issued with release 1.0
date: 13 December 2026
prepared_by: Naorin Islam Rupon (Intern), with engineering assistance
classification: Internal - Project Documentation
history:
  - 1.0 | 13 December 2026 | Design baseline for implementation | Project team
  - 1.1 | 13 December 2026 | Updated to match the implemented system | Project team
---

Document: SBL-AICB-DB-001, version 1.0. Traces to SRS section 8. The authoritative definition is the SQLAlchemy models in `backend/app/db/models.py` and the Alembic migrations in `backend/alembic/versions/`.

# 1. Stores

| Store | Holds | Source of truth? |
|---|---|---|
| PostgreSQL | All application state: users, sessions, sources, collection runs, documents, versions, structured records, chunks (+ full-text vectors), index jobs, conversations, messages, feedback, audit log | Yes |
| Qdrant | Dense vectors and payloads of approved chunks | No: rebuildable from PostgreSQL |
| Redis | Answer cache, rate-limit counters, current index version | No: disposable |
| `data/` directory | Immutable raw files, processed text, exported JSON and reports | Raw files yes; the rest rebuildable |

# 2. Entity Relationships

```
admin_users 1─* admin_sessions
admin_users 1─* audit_logs (actor)
sources 1─* collection_events *─1 collection_runs
documents 1─* document_versions
documents 1─* knowledge_records
documents 1─* chunks
conversations 1─* messages 1─0..1 feedback
index_jobs (standalone)
```

# 3. Tables

## 3.1 admin_users
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| username | varchar(64) unique | `^[A-Za-z0-9._-]{3,64}$` |
| password_hash | text | Argon2id |
| role | enum(viewer, knowledge_admin, super_admin) | |
| is_active | boolean | |
| failed_attempts | int | reset on success |
| locked_until | timestamptz null | 15-minute lock after 5 failures |
| created_at, last_login_at | timestamptz | |

## 3.2 admin_sessions
id uuid PK, user_id FK, refresh_hash (SHA-256 of refresh token), csrf_hash, created_at, expires_at (absolute 8 h), revoked_at null. Raw tokens are never stored.

## 3.3 sources
id uuid PK, url text unique, host varchar, category_hint varchar null, enabled bool, created_at. URL must be HTTPS on an allow-listed host.

## 3.4 collection_runs and collection_events
Runs: id, trigger (cli/admin), started_at, finished_at, status (running/succeeded/failed/partial), counters (pages_fetched, documents_new, documents_changed, documents_unchanged, failures). Events: id, run_id FK, url, outcome (fetched/unchanged/new_version/skipped_robots/failed/duplicate), http_status, reason, at.

## 3.5 documents
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| category | enum(deposit, loan, service, branch, atm, faq, policy, general) | |
| title | text | |
| description | text null | |
| source_url | text null | null only for manual uploads without URL |
| source_type | enum(website, pdf, circular, faq, public_document, manual_upload, json_import) | |
| language | enum(bn, en, mixed) | |
| status | enum(pending, approved, rejected, archived) | default pending |
| current_version | int | latest version number |
| approved_version | int null | version currently in the index |
| publication_date | date null | never guessed |
| collected_at | timestamptz | |
| last_verified_at | timestamptz null | set on approval |
| verified_by | uuid FK null | |
| rejection_reason | text null | |
| flags | jsonb | e.g. `{"injection_suspect": true, "image_pdf": true}` |
| created_at, updated_at | timestamptz | |

Index: (status, category); unique (source_url) where source_url is not null.

## 3.6 document_versions
id, document_id FK, version int, content_hash char(64), raw_path text (relative to data/), extracted_text text, extraction_status enum(ok, partial, failed), extraction_error text null, created_at. Unique (document_id, version) and (document_id, content_hash).

## 3.7 knowledge_records
id, document_id FK null, record_type enum(deposit, loan, service, branch, atm, faq, policy), data jsonb (schema-validated), status (same enum as documents), version, created_at, updated_at. Branch and ATM directory endpoints read approved rows of this table.

## 3.8 chunks
id uuid, document_id FK, version int, chunk_index int, text text, char_count int, category, language, tsv tsvector generated always as to_tsvector('simple', text) stored, point_id uuid (deterministic UUIDv5 of document_id:version:chunk_index), indexed bool. GIN index on tsv; index on document_id.

## 3.9 index_jobs
id, kind (full, incremental, document), status (queued, running, succeeded, failed), started_at, finished_at, chunks_indexed, collection_name, error.

## 3.10 conversations, messages, feedback
Conversations: id, session_hash (SHA-256 of the session cookie, never the raw value), created_at, updated_at. Messages: id, conversation_id FK cascade, role (user/assistant), content (masked), language, intent, citations jsonb, latency_ms, flags jsonb, created_at. Feedback: id, message_id FK unique, rating (helpful/not_helpful), comment ≤ 500, created_at. Retention job deletes conversations older than `CHAT_RETENTION_DAYS`.

## 3.11 audit_logs
id bigserial, actor_id FK null, actor_username, action varchar, target_type, target_id, details jsonb, ip inet null, result (success/failure), at. A trigger rejects UPDATE and DELETE (append-only, SRS 8.2 rule 4).

# 4. Qdrant Collection

Name `sbl_kb_v{n}` behind alias `sbl_kb`. Vector size 1,024, cosine. Payload: document_id, version, chunk_index, category, language, title, source_url, last_verified_at, text. Payload indexes: category (keyword), language (keyword), document_id (keyword).

# 5. Redis Keys

| Key | Purpose | TTL |
|---|---|---|
| `sbl:index_version` | Current index version integer | none |
| `sbl:ans:{v}:{sha256(lang|normalised question)}` | Cached answer JSON | 1 h |
| `sbl:rl:{scope}:{ip}:{window}` | Rate-limit counter | window |

# 6. Migrations and Data Integrity

Alembic owns the schema (NFR-MNT-03). Documents are never deleted (archive). Raw files are referenced by relative path and verified by hash during reports.
