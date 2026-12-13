# Sonali Bank AI Chatbot

**Local, bilingual (Bangla / English) AI assistant and knowledge management system for Sonali Bank PLC public information.**

The assistant answers questions about Sonali Bank's public products, services, branches and ATMs **only from
information that an administrator has verified**, and cites the official source for every answer. Every
component runs on your own hardware: no customer data is collected and no external AI service is called.

![Python](https://img.shields.io/badge/python-3.12-blue) ![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688) ![React](https://img.shields.io/badge/React-19-61dafb) ![Qdrant](https://img.shields.io/badge/vector%20DB-Qdrant-dc244c) ![Ollama](https://img.shields.io/badge/LLM-Qwen3%208B%20(local)-black)

---

## Contents

- [Features](#features)
- [Architecture](#architecture)
- [Installation](#installation)
- [Usage](#usage)
- [Testing](#testing)
- [Repository layout](#repository-layout)
- [Documentation](#documentation)
- [Security and data principles](#security-and-data-principles)
- [Known limitations](#known-limitations)

## Features

**Customer assistant**
- Floating chat launcher with a compact panel. Bangla / English switch.
- Streaming answers revealed word by word.
- Live progress driven by real server events: searching, reading N sources, writing, checking facts, with elapsed time.
- Every answer cites its sources as readable titles that open the official page (raw file names and URLs are never shown).
- Copy, feedback (helpful / not helpful), and conversation history kept in PostgreSQL.
- Refuses politely when verified information is missing, instead of guessing.

**Knowledge dashboard** (`/admin`)
- Verification queue: review each document against its original, then approve, reject, archive or re-extract it.
- PDF upload, JSON import and export.
- Collection runs, indexing jobs, data-quality reports and user feedback.
- Audit log, plus user and role management (viewer, knowledge admin, super admin).

**Data and retrieval pipeline**
- Collector that respects robots.txt and is rate-limited.
- HTML and PDF extraction that detects scanned and mis-encoded PDFs.
- Bangla-aware cleaning and chunking.
- Structured records validated against a schema (branches, ATMs, deposits, loans, services, FAQ).
- Hybrid retrieval: dense bge-m3 search plus a keyword and directory lookup, with an optional cross-encoder reranker.
- Answer validation, then indexing of approved documents only, with an atomic alias switch.

## Architecture

```
 Browser (React chat + admin)
        |  HTTPS
   Nginx (TLS, security headers)
        |
   FastAPI backend ──── PostgreSQL   documents, versions, records, conversations, audit
        |        ├────── Redis        rate limits, answer cache, sessions
        |        ├────── Qdrant       vector index (alias -> versioned collection)
        |        └────── Ollama       qwen3:8b (answers), bge-m3 (embeddings)
        |
   Pipeline scripts: collect -> extract -> clean -> chunk -> verify (human) -> index
```

Details: [docs/SYSTEM_ARCHITECTURE.md](docs/SYSTEM_ARCHITECTURE.md) and [docs/RAG_ARCHITECTURE.md](docs/RAG_ARCHITECTURE.md).

## Installation

The full step-by-step guide, with a check after every step and a troubleshooting table, is in
**[INSTALL.md](INSTALL.md)**. Short version for macOS or Linux:

**Prerequisites:** Python 3.12, Node.js 22+, PostgreSQL 15+, Redis 7+, Docker (for Qdrant), Ollama and uv. You need at least 16 GB RAM.

```bash
git clone https://github.com/khalil2357/sonalibank-aichatbot.git && cd sonalibank-aichatbot

# 1. configuration: set JWT_SECRET and POSTGRES_PASSWORD (openssl rand -hex 32)
cp .env.example .env

# 2. database role and databases (use the POSTGRES_PASSWORD from .env)
psql -d postgres -c "CREATE ROLE sbl_app LOGIN PASSWORD '<POSTGRES_PASSWORD>';"
psql -d postgres -c "CREATE DATABASE sbl_kb OWNER sbl_app;"
psql -d postgres -c "CREATE DATABASE sbl_test OWNER sbl_app;"

# 3. vector store and local models
docker run -d --name sbl-qdrant-dev -p 127.0.0.1:6333:6333 -v sbl_qdrant_dev:/qdrant/storage qdrant/qdrant:v1.20.3
ollama pull qwen3:8b && ollama pull bge-m3

# 4. backend
uv venv -p 3.12 .venv
uv pip install --python .venv/bin/python -r backend/requirements.txt -r backend/requirements-dev.txt
(cd backend && ../.venv/bin/alembic upgrade head)
.venv/bin/python scripts/create_admin.py --username admin --role super_admin   # prompts for a password
(cd backend && ../.venv/bin/uvicorn app.main:app --port 8000)

# 5. frontend (new terminal)
cd frontend && npm ci && npm run dev
```

Check it is up: `curl localhost:8000/api/v1/health/ready` should report every dependency as `ok`.

**Docker Compose** (production-style, behind Nginx TLS):

```bash
docker compose up -d --build                                                   # Linux
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --build   # Linux + NVIDIA GPU
docker compose -f docker-compose.yml -f docker-compose.mac.yml up -d --build   # macOS (host Ollama)
```

See [docs/DEPLOYMENT_GUIDE.md](docs/DEPLOYMENT_GUIDE.md) for certificates, secrets, backup and restore.

## Usage

| URL | What |
|---|---|
| http://localhost:5173/ | Customer chat (floating launcher, bottom right) |
| http://localhost:5173/admin | Knowledge dashboard |
| http://localhost:8000/api/v1/docs | OpenAPI documentation (when `ENABLE_API_DOCS=true`) |

A fresh install has an empty knowledge base. Collect public pages with `.venv/bin/python scripts/collect.py`,
then approve documents in the dashboard. Approved documents are indexed automatically
([INSTALL.md section 7](INSTALL.md#7-load-knowledge)).

## Testing

```bash
HF_HUB_OFFLINE=1 .venv/bin/python -m pytest tests/unit tests/security tests/integration
(cd frontend && npm run lint && npm run build)
.venv/bin/python scripts/evaluate_rag.py     # bilingual answer-quality evaluation
.venv/bin/python scripts/benchmark.py        # latency and concurrency
scripts/security_scan.sh                     # pip-audit, npm audit, bandit, secret grep
```

## Repository layout

| Path | Contents |
|---|---|
| `backend/` | FastAPI application (`app/`), Alembic migrations, pinned requirements |
| `frontend/` | React 19 + TypeScript + Tailwind v4 (chat at `/`, dashboard at `/admin`) |
| `scripts/` | Collection, import, admin creation, re-index, knowledge outputs, evaluation, benchmark, security scan, backup and restore, PDF renderer |
| `tests/` | `unit/`, `integration/`, `security/`, `evaluation/` question set |
| `data/` | Structured JSON, metadata, generated knowledge reports and evaluation results (raw downloads are not committed); see [data/README.md](data/README.md) |
| `docs/` | Project documentation (Markdown and PDF) |
| `docker/`, `docker-compose*.yml` | Container images, Nginx proxy, Prometheus |
| `vector_db/` | Notes on the Qdrant index |

## Documentation

| Document | Topic |
|---|---|
| [PRD](docs/PRD.md) / [SRS](docs/SRS.md) | Product requirements and software requirements specification |
| [System architecture](docs/SYSTEM_ARCHITECTURE.md) | Components, data flow, deployment topology |
| [Database design](docs/DATABASE_DESIGN.md) | Schema, ERD, retention |
| [RAG architecture](docs/RAG_ARCHITECTURE.md) | Ingestion, chunking, retrieval, validation |
| [Security architecture](docs/SECURITY_ARCHITECTURE.md) | Threat model and controls |
| [Data collection strategy](docs/DATA_COLLECTION_STRATEGY.md) | Sources, robots.txt, verification |
| [API documentation](docs/API_DOCUMENTATION.md) | Public and admin endpoints |
| [Deployment guide](docs/DEPLOYMENT_GUIDE.md) | Production setup, backup, monitoring |
| [Testing strategy](docs/TESTING_STRATEGY.md) | Test levels and evaluation |
| [User guide](docs/USER_GUIDE.md) | Customer chat and dashboard |
| [Implementation log](docs/IMPLEMENTATION_LOG.md) | What was built and verified, phase by phase |

Each document is also available as a PDF next to its Markdown source.

## Security and data principles

- Only information verified by an administrator is answered; unknown values stay unknown and are never invented.
- Every answer cites its official source. Retrieved text is treated as data, never as instructions.
- The public chat API is separate from the administrative API and cannot reach it.
- The chat never asks for or stores PINs, OTPs, passwords or card numbers.
- Secrets come only from the environment (`.env` is git-ignored; see [.env.example](.env.example)).
- Original source files are never overwritten; every administrative action is audited.
- The collector respects robots.txt and website policies.

## Known limitations

- Answer latency is about 20 to 30 seconds per new question with `qwen3:8b` on an Apple M4 (16 GB). Repeated questions are served from the cache.
- Bangla retrieval quality is measured lower than English; see `data/reports/evaluation/rag_evaluation.json`.
- Some official pages are excluded by the website's robots.txt, so circulars must be imported manually.
- This is an independent project built on public information. It is not an official Sonali Bank PLC service.

---

Contributor: **Naorin Islam Rupon** (Intern), with engineering assistance.
