---
title: System Architecture
subtitle: Sonali Bank Local AI Banking Chatbot and Knowledge Management System
doc_id: SBL-AICB-ARC-001
version: 1.1
status: Issued with release 1.0
date: 13 December 2026
prepared_by: Naorin Islam Rupon (Intern), with engineering assistance
classification: Internal - Project Documentation
history:
  - 1.0 | 13 December 2026 | Design baseline for implementation | Project team
  - 1.1 | 13 December 2026 | Updated to match the implemented system | Project team
---

Document: SBL-AICB-ARC-001, version 1.0, 13 December 2026. Traces to SRS sections 2, 3 and 6.

# 1. Context

```
 Customer browser ──HTTPS──> Nginx ──> /            React SPA (chat, admin)
                                  ├──> /api/v1/*    FastAPI backend
                                  └──x /metrics     (blocked externally)
 FastAPI ──> PostgreSQL   documents, versions, chunks (+FTS), users, audit, conversations
         ──> Redis        answer cache, rate-limit counters, index version
         ──> Qdrant       dense vectors of APPROVED chunks only (alias sbl_kb)
         ──> Ollama       qwen3:8b generation, bge-m3 embeddings
         ──> Reranker     bge-reranker-v2-m3 cross-encoder (in-process, optional)
 Worker / CLI scripts ──> official website (collection only, robots.txt honoured)
```

Run-time customer traffic never leaves the host: the only outbound HTTP is the collector, which runs on administrator request.

# 2. Request Path (public chat)

| Step | Module | Responsibility |
|---|---|---|
| 1 | `api/routes/chat.py` | Pydantic validation, session cookie, rate limit |
| 2 | `security/input_guard.py` | Length, control chars, sensitive-number masking, prompt-injection screen |
| 3 | `rag/language.py` | Bangla/English detection by Bengali-script ratio |
| 4 | `rag/classifier.py` | Intent classification (keyword lexicon, both languages) |
| 5 | `rag/retriever.py` | Dense search (Qdrant, category filter) + PostgreSQL full-text, RRF fusion |
| 6 | `rag/reranker.py` | Cross-encoder rerank; threshold; graceful fallback |
| 7 | `rag/context.py` | Numbered, delimited source blocks within a token budget |
| 8 | `llm/ollama.py` | Generation (stream or not), think-tag stripping |
| 9 | `rag/validator.py` | Numeric-fact grounding, citation repair, leak check |
| 10 | `services/chat_service.py` | Orchestration, caching, persistence, metrics |

Greeting and out-of-scope intents short-circuit before retrieval. No candidate above threshold short-circuits before the LLM (SRS FR-RAG-07).

# 3. Backend Layering

```
backend/app/
  api/          routers only: public (chat, directory, health) and admin (auth, documents,
                sources, collections, indexing, admin) — separate dependency chains
  core/         config (pydantic-settings), logging, errors, security primitives, metrics
  db/           SQLAlchemy models, async session, Alembic migrations
  schemas/      Pydantic request/response models and knowledge JSON schemas
  services/     business logic: chat, knowledge, collection, indexing, auth, audit, reports
  rag/          language, classifier, retriever, reranker, context, validator, prompts
  llm/          Ollama client (generation, embeddings) behind Protocols
  pipeline/     collector, extractors (HTML, PDF), cleaner, chunker, categoriser, dedupe
  security/     input guard, injection patterns, rate limiter, headers middleware
```

Routers depend on services; services depend on repositories (SQLAlchemy sessions) and provider interfaces (`EmbeddingProvider`, `LLMProvider`, `Reranker`, `VectorStore`). Providers are chosen in `core/deps.py` from configuration, which satisfies NFR-MNT-04.

# 4. Frontend

One Vite React application with two route trees:

- `/` customer chat: sidebar (session conversations), chat area, welcome screen with suggested questions, composer, source panel, language selector.
- `/admin/*` dashboard: login, overview, documents, verification queue, sources and collection, indexing, reports, audit log, users.

Data access uses TanStack Query over an Axios client that sends cookies and the CSRF header. Answers are rendered as text with a minimal safe Markdown subset (no raw HTML).

# 5. Data Pipeline

```
collect (robots-aware crawler / manual import)
  -> data/raw/{website,pdf,...}/<sha256>.<ext>   immutable, + sources.json, collection_logs.json
extract (HTML main text + tables; PyMuPDF text + tables)
  -> data/processed/extracted_text/
clean (NFC, whitespace, boilerplate)  -> data/processed/cleaned_text/
categorise + structure                -> data/structured/*.json (schema-validated, nulls for unknowns)
load into PostgreSQL as documents (status = pending)
admin approval -> chunk -> embed (batch) -> Qdrant upsert ; FTS vector in PostgreSQL
```

# 6. Key Architecture Decisions

| ID | Decision | Rationale | Alternatives considered |
|---|---|---|---|
| AD-01 | Implement the RAG pipeline directly on qdrant-client, PostgreSQL FTS and the Ollama HTTP API instead of LlamaIndex | Each stage (filters, isolation of approved content, fusion, validation) must be explicit and auditable for a bank; LlamaIndex adds a large dependency tree and abstractions that obscure prompt and retrieval behaviour. Interfaces keep a later swap possible | LlamaIndex (recommended in brief) |
| AD-02 | Embeddings through Ollama `bge-m3` | Same runtime as the LLM; no PyTorch needed for embeddings; 1,024-dim multilingual dense vectors | sentence-transformers BGE-M3 |
| AD-03 | Keyword leg of hybrid search in PostgreSQL full-text (`simple` configuration) | No extra service; `simple` tokenises Bangla on whitespace without stemming errors; approval status is enforced in the same query | BGE-M3 sparse vectors in Qdrant (not exposed by Ollama) |
| AD-04 | Reranker `BAAI/bge-reranker-v2-m3` via sentence-transformers, optional | Multilingual including Bangla; if the model cannot load, fusion scores are used and a warning is logged | bge-reranker-base (English/Chinese only) |
| AD-05 | Separate Qdrant collection per full build with an alias switch | Atomic swap; production never sees a half-built index | In-place rebuild |
| AD-06 | Cookie-based admin sessions (JWT access token in HttpOnly cookie) plus double-submit CSRF token | Tokens unreadable by JavaScript; CSRF mitigated | Bearer tokens in localStorage (XSS-exposed) |
| AD-07 | Background work (collection, indexing) as FastAPI background tasks recorded in job tables, also runnable as CLI scripts | Avoids a separate queue service for a single-host deployment | Celery/RQ |
| AD-08 | Response validation by numeric grounding | Rates and charges are the highest-risk hallucinations and are mechanically checkable | LLM-as-judge (slow, itself fallible) |

# 7. Deployment View

Docker Compose on one host: `nginx` (publishes 80/443, serves the built SPA), `backend`, `postgres`, `redis`, `qdrant`, `ollama`, optional `prometheus` and `grafana` under the `monitoring` profile. All services share a private network; only Nginx publishes ports. Named volumes persist state. On Apple Silicon, Ollama is better run natively (Metal GPU is not available inside Linux containers); the compose file supports pointing `OLLAMA_BASE_URL` at the host. See DEPLOYMENT_GUIDE.md.
