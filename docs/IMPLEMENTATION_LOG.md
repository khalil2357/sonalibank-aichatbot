---
title: Implementation Log
subtitle: Sonali Bank Local AI Banking Chatbot and Knowledge Management System
doc_id: SBL-AICB-LOG-001
version: 1.0
status: Record of implementation
date: 13 December 2026
prepared_by: Naorin Islam Rupon (Intern), with engineering assistance
classification: Internal - Project Documentation
history:
  - 1.0 | 13 December 2026 | Phases 01-16 recorded | Project team
---

# 1. Purpose

This log records, phase by phase, what was built, how it was verified, and the defects found and corrected. Figures are those measured at the time. The final measured results are in the Final Report.

# 2. Phase Record

| Phase | Delivered | Verified by |
|---|---|---|
| 01 Requirements | PRD and SRS (Markdown and PDF), architecture, database, RAG, security, data collection and testing documents | PDFs rendered with embedded Times New Roman and Noto Serif Bengali; page counts, fonts, clipping and Bangla shaping inspected |
| 02 Repository and environment | Directory structure, .env.example, .gitignore, Python 3.12 virtual environment, local PostgreSQL, Redis, Ollama, Qdrant container | Service connections tested |
| 03 Backend and database | FastAPI application, 14 tables, Alembic migration with append-only audit trigger | Upgrade, downgrade and re-upgrade on an empty database |
| 04 Data collection | Robots-respecting collector, 42 seed addresses, content-addressed originals, sources and collection logs | 64 documents collected; robots exclusions and skips logged with reasons |
| 05 Extraction | HTML main-content extraction with tables; PDF text and tables; detection of image-only, scanned, mis-encoded and unreadable PDFs | Unit tests; corpus inspection |
| 06 JSON knowledge base | JSON Schemas per category, structured records, export and import | Export validated: 0 invalid records |
| 07 Embedding and Qdrant | bge-m3 embeddings, deterministic point ids, alias-based collections | Vector points equal indexed chunks |
| 08 Ollama | Qwen3 8B generation (thinking disabled), embedding client, warm-up, concurrency limit | Live answers in both languages |
| 09 RAG | Language detection, intent classification, hybrid dense and keyword retrieval, RRF fusion, cross-encoder reranking, context budget, answer validation and repair, answer cache, streaming | Unit tests; live evaluation |
| 10 Authentication and dashboard | Argon2id, lockout, JWT cookies, refresh rotation, CSRF, roles, all dashboard pages | Playwright walkthrough of every page; security tests |
| 11 Chatbot frontend | Chat, history, suggestions, language selector, citations and source panel, copy, feedback, mobile layout | Playwright run in Bangla with screenshots; no console errors |
| 12 UI integration | SSE streaming with validated final answer; dashboard actions wired to the API | Browser checks |
| 13 Security | Input guard, injection screening, masking, rate limits, body limits, headers, audit, separation of public and admin APIs | 53 security tests; dependency and static scans |
| 14 Performance | Reranker optimisation, answer cache, model warm-up | Benchmark script |
| 15 Testing | Unit, integration, security and bilingual evaluation suites | Results in the Final Report |
| 16 Deployment | Dockerfiles, Compose with health checks, Nginx TLS proxy, backup and restore, deployment and user guides | Compose deployment tested on Colima (see Deployment Guide) |

# 3. Defects Found and Corrected

| Area | Defect | Cause | Correction | Proof |
|---|---|---|---|---|
| PDF rendering | Bangla vowel signs in wrong order | ReportLab drew unshaped glyphs | Enabled HarfBuzz shaping | 300 dpi page inspection |
| PDF rendering | Danda drawn with a wrong glyph | Danda fell into the Latin font run | Included U+0964/U+0965 in the Bengali run | Page inspection |
| PDF rendering | Empty boxes for symbols such as the telephone sign and Symbol-font bullets | Characters absent from Times New Roman | Renderer replaces known symbols with words, drops others and reports them | Glyph coverage check over every generated PDF |
| Collector | Every re-crawl created new versions | Dynamic markup changed the raw bytes | Change detection on extracted main text for HTML | Re-crawl: 62 unchanged |
| Extraction | Menus taken as main content; section headings deleted; accordion headings lost | Over-broad selectors | Exact-id roots with a 50% text rule; whole-class matching; unwrap heading buttons | Unit tests |
| Extraction | Embedded PDFs not followed | iframe/embed/object sources ignored | Follow those sources | Collection log |
| Extraction | Scanned PDF table text clipped mid-word | Table detector misplaced column edges | Tables whose words are not in the page text are discarded | Corpus survey |
| Extraction | Bangla PDFs with mis-mapped text layer accepted as good text | PDF producer's broken font mapping | Detector based on impossible vowel-sign sequences marks them partial | 0 per 1000 in good text, 19-27 in broken files; unit test |
| Extraction | Scanned and legacy-font PDFs with gibberish text accepted | Poor embedded OCR, Bijoy-encoded Bangla | Word-likeness detector marks them unreadable; scanned pages flagged for reviewers | Readable documents 0.46 or more, unreadable 0.14-0.22; unit test |
| Answers | "12%" accepted when only "12 months" was in the source | Numeric check ignored units | Percentage-specific grounding | Unit test |
| Answers | Wrong Bangla term for borrower; stray Devanagari letters; invented "no documents required" | Model behaviour | Glossary in prompt; script repair; filler removal | Live answers |
| Answers | Truncated answers | 512-token limit | 900 tokens and trimming of incomplete sentences | Live answers |
| Retrieval | Archived documents could still be retrieved | Vector deletion failure was swallowed and vector hits were not checked against the database | Delete failures fail the job; every vector hit is checked against approved chunks; incremental jobs delete orphan vectors | Integration tests; dev index reconciled to equal counts |
| Directory | Bangla place names not matched to English records | Records are in English | Gazetteer of divisions and districts with Bangla case endings | Unit tests |
| Performance | Reranking took 4-11 seconds | fp32, 512 tokens, 20 candidates | fp16, 384 tokens, 12 candidates: about 1.3-1.7 seconds | Timings in answers |
| Security | Bidirectional control characters written literally in a source file | Trojan Source risk | Escaped in the regular expression | Bandit clean |
| Deployment | Uvicorn configured to trust forwarded headers from any address | Would bypass the application's trusted-proxy check | Removed; only the Nginx address is trusted | Configuration review |
| Environment | Docker virtual machine stopped | 6 GB VM, 8B model and reranker exceeded 16 GB | VM reduced to 2 GB for development | Services restored; documented |

# 4. Knowledge Administration in Development

All approvals in the development database were made by the development administrator account for pipeline testing. In production, every document must be reviewed and approved by an authorised Sonali Bank Knowledge Administrator. Development actions recorded in the audit log include: approval of 59 collected documents, rejection of one page marked "Under Construction", archiving of eight PDFs whose text layer is unreadable or mis-encoded, and a text edit of micro-credit.pdf that removed a garbled table from a scanned page (page 1 text unchanged).
