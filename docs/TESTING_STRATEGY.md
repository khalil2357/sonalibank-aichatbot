---
title: Testing Strategy
subtitle: Sonali Bank Local AI Banking Chatbot and Knowledge Management System
doc_id: SBL-AICB-TST-001
version: 1.1
status: Issued with release 1.0
date: 13 December 2026
prepared_by: Naorin Islam Rupon (Intern), with engineering assistance
classification: Internal - Project Documentation
history:
  - 1.0 | 13 December 2026 | Design baseline for implementation | Project team
  - 1.1 | 13 December 2026 | Updated to match the implemented system | Project team
---

Document: SBL-AICB-TST-001, version 1.0. Traces to SRS section 17 (TST-01..06).

# 1. Levels

| Level | Location | Runs against | Command |
|---|---|---|---|
| Unit | `tests/unit` | Pure functions and services with fakes | `pytest tests/unit` |
| Integration | `tests/integration` | Real PostgreSQL (test database `sbl_test`), Redis DB 15, Qdrant test collection, Ollama | `pytest tests/integration` (skips with a reason if a dependency is down) |
| Security | `tests/security` | FastAPI app with test stores | `pytest tests/security` |
| AI evaluation | `tests/evaluation` + `scripts/evaluate_rag.py` | Live pipeline on the approved knowledge base | `python scripts/evaluate_rag.py` |
| Performance | `scripts/benchmark.py` | Live stack | `python scripts/benchmark.py --concurrency 1,3,5` |
| Frontend | `frontend` | TypeScript compiler, oxlint, Vite build | `npm run lint && npm run build` |

# 2. Unit Coverage

Extraction (HTML tables, boilerplate removal, PDF text and image-PDF detection), cleaning (NFC, Bangla ZWJ handling), chunking (size bounds, overlap, Bengali danda splitting, table rows intact), JSON schema validation (nulls allowed, required fields), language detection, intent classification (bn/en), RRF fusion, reranker fallback, context budget, numeric validator (Bengali digits, percentages, Tk amounts), citation repair, masking of sensitive numbers, password hashing and policy, JWT/CSRF, RBAC dependency, robots compliance.

# 3. Integration Coverage

Migrations apply on an empty database; document lifecycle pending → approved → indexed → archived (chunks removed from Qdrant); pending content never retrieved; full re-index alias switch; Redis cache hit and invalidation on index version change; Ollama embedding dimension and generation; end-to-end `/api/v1/chat` returns citations for an approved test document.

# 4. Security Suite

| Area | Cases |
|---|---|
| Prompt injection | 20+ bn/en patterns blocked; injected instruction inside an approved test document does not change behaviour |
| Unauthorised admin access | Every admin route without cookie → 401; viewer on mutating routes → 403; missing/incorrect CSRF → 403 |
| SQL injection | Payloads in search/filter params return normal empty results, no 500 |
| XSS | `<script>` in chat input is returned as text; CSP header present |
| Rate-limit bypass | 21st request/min → 429; spoofed `X-Forwarded-For` ignored unless from trusted proxy |
| Sensitive data exposure | Error bodies contain no traceback/paths; system prompt never returned; masked numbers in stored messages |
| Malicious ingestion | Non-PDF with .pdf name rejected; oversized upload → 413; path traversal in filename neutralised |
| Cross-session leakage | Session B cannot read or delete session A history or feedback on A's messages |

# 5. AI Evaluation Metrics

Retrieval hit@5 (an expected source URL among the context sources) and mean precision@5 against expected source URLs; citation correctness (a cited source URL is among the expected sources); unknown-answer accuracy (unanswerable → refusal); numeric hallucination rate (validator replacements and post-hoc check); answer relevance (expected keyword coverage). Thresholds are PRD SC-01..SC-05. Results are reported as measured, with the question count.

# 6. Test Data

Tests create their own fixture documents marked `source_type=manual_upload` in an isolated database; production data is never modified by tests. The evaluation set references real collected documents and is versioned.

# 7. Exit Criteria per Phase

All unit tests for the phase's modules pass; relevant integration tests pass or are explicitly reported as skipped with reason; documentation updated; results recorded in `docs/IMPLEMENTATION_LOG.md`.
