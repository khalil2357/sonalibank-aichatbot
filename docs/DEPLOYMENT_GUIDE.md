---
title: Deployment Guide
subtitle: Sonali Bank Local AI Banking Chatbot and Knowledge Management System
doc_id: SBL-AICB-DEP-001
version: 1.0
status: Issued with release 1.0
date: 13 December 2026
prepared_by: Naorin Islam Rupon (Intern), with engineering assistance
classification: Internal - Project Documentation
history:
  - 1.0 | 13 December 2026 | First issue: Docker Compose deployment, backup and restore, operations | Project team
---

# 1. Deployment Model

The system runs on one server inside the bank's network as a set of containers managed by Docker Compose. Only the Nginx edge proxy publishes ports. All other services are on an internal Docker network that has no route to the internet.

| Service | Image | Purpose | Network | Persistent volume |
|---|---|---|---|---|
| nginx | nginxinc/nginx-unprivileged 1.27 | TLS termination, security headers, coarse rate limits, routing; blocks /metrics and API docs | edge + internal (fixed address 172.28.0.10) | none (configuration and certificates mounted read-only) |
| frontend | built from docker/frontend | Static customer and dashboard application | internal | none |
| backend | built from docker/backend | FastAPI API, RAG pipeline, reranker, collector | internal (+ egress for the first model download) | appdata (/data), hfmodels |
| postgres | postgres 17-alpine | Documents, versions, records, chunks, users, audit log, conversations | internal | pgdata |
| redis | redis 7-alpine (password, AOF, 256 MB LRU) | Answer cache, rate-limit counters, index version | internal | redisdata |
| qdrant | qdrant/qdrant v1.20.3 | Vector index (alias sbl_kb) | internal | qdrantdata |
| ollama | ollama/ollama | Qwen3 8B generation and bge-m3 embeddings | internal + egress (model download) | ollamamodels |
| ollama-init | ollama/ollama | One-shot job that pulls the two models | internal + egress | ollamamodels |
| prometheus | prom/prometheus (profile monitoring) | Scrapes backend:8000/metrics | internal | prometheus |

The backend container runs as an unprivileged user (uid 10001) under tini, applies database migrations at start, and is limited to 4 GB of memory. Nginx runs unprivileged on ports 8080 and 8443 inside the container.

# 2. Server Requirements

| Item | Minimum | Recommended | Notes |
|---|---|---|---|
| CPU | 4 cores | 8 or more cores | Reranker and embeddings use the CPU in containers |
| Memory | 16 GB | 32 GB | Qwen3 8B Q4_K_M needs about 5.2 GB at an 8,192-token context; reranker about 1.2 GB; PostgreSQL, Qdrant and Redis about 1.5 GB |
| GPU | none | NVIDIA GPU with 8 GB or more | Without a GPU, answers are several times slower. On a development Mac with 16 GB and Metal, measured answer times are reported in docs/FINAL_REPORT.md |
| Disk | 30 GB | 60 GB SSD | Models about 6 GB; images about 4 GB; data grows with collected documents |
| OS | Linux with Docker Engine 24+ and Compose v2 | Ubuntu 24.04 LTS | macOS works for testing (section 9) |

# 3. Configuration and Secrets

All configuration comes from `.env` in the project directory (template: `.env.example`). Never commit `.env`. Set at least:

| Variable | Value |
|---|---|
| JWT_SECRET | At least 32 random characters: `openssl rand -base64 48` |
| POSTGRES_PASSWORD | Random: `openssl rand -base64 24` |
| REDIS_PASSWORD | Random: `openssl rand -base64 24` |
| PUBLIC_ORIGIN | The address users open, for example `https://ai.example.bank` |
| HTTP_PORT, HTTPS_PORT | Published ports (defaults 8080 and 8443); use 80 and 443 on a server |

Compose builds the database, Redis, Qdrant and Ollama addresses itself, sets `APP_ENV=production`, `COOKIE_SECURE=true` and `ENABLE_API_DOCS=false`, and trusts `X-Forwarded-For` only from the Nginx address. Restrict the file: `chmod 600 .env`.

TLS: place the certificate chain and key in `docker/nginx/certs/fullchain.pem` and `privkey.pem`. For a local test only, `scripts/gen_dev_cert.sh` creates a self-signed pair valid for 30 days.

# 4. First Installation

```
git clone <repository> sonali-bank-ai && cd sonali-bank-ai
cp .env.example .env && chmod 600 .env        # edit the values of section 3
# install the TLS certificate (section 3)
docker compose up -d --build
docker compose logs -f ollama-init            # wait until both models are pulled (about 6 GB)
docker compose ps                             # every service healthy
docker compose exec backend python /app/scripts/create_admin.py --username <name> --role super_admin
```

`create_admin.py` asks for the password (at least 12 characters, three character classes); it is never passed on the command line.

The first start of the backend downloads the reranker weights (about 2.3 GB) into the `hfmodels` volume. In an environment without internet access, copy a prepared `hfmodels` volume and `ollamamodels` volume from a connected machine, then remove the `egress` network from the backend, ollama and ollama-init services.

Then open `https://<host>/admin`, sign in, run a collection (Sources and collection), review and approve documents in the Verification queue, and confirm on Indexing that vectors were created. Customers use `https://<host>/`.

To move an existing knowledge base from another installation, restore a backup (section 6) instead of collecting again.

# 5. Health Checks and Monitoring

| Check | Command | Healthy result |
|---|---|---|
| Container health | `docker compose ps` | every service `healthy` (ollama-init `exited (0)`) |
| Liveness | `curl -k https://<host>/api/v1/health` | `{"status":"ok"}` |
| Readiness | `curl -k https://<host>/api/v1/health/ready` | `postgres`, `redis`, `qdrant`, `ollama`, `reranker` all `ok` |
| Index | dashboard Indexing page | vector points equal indexed chunks |
| Metrics | `docker compose --profile monitoring up -d prometheus` | Prometheus scrapes request, retrieval, LLM, cache, refusal and injection counters |

Logs are JSON on standard output (`docker compose logs backend`), rotated at 10 MB x 5 files per container. Logs contain request ids, routes, status codes and durations; long digit sequences and secret-like keys are redacted; question text is not logged.

# 6. Backup and Restore

`scripts/backup.sh [directory]` writes a timestamped folder containing:

| File | Content |
|---|---|
| postgres.dump | Full database, PostgreSQL custom format |
| appdata.tgz | The data volume: collected originals, processed text, exports, reports |
| qdrant-<collection>.snapshot | Snapshot of the live vector collection |
| SHA256SUMS | Checksums verified before any restore |

Redis is not backed up; it holds only caches and counters. Schedule a daily backup with cron, keep at least 14 copies, and copy them to separate storage. The backup folder is created with mode 700 and files with mode 600 because the database contains administrator password hashes and the audit log.

`scripts/restore.sh <backup-folder>` verifies the checksums, asks for confirmation, stops the API, replaces the database and the data volume, starts the API, and rebuilds the vector index from the approved documents in the database (`--qdrant-snapshot` restores the snapshot instead of re-embedding). Test a restore at least every quarter on a separate machine.

# 7. Upgrades

1. Take a backup (section 6).
2. `git pull` (or copy the new release), review `.env.example` for new settings.
3. `docker compose build && docker compose up -d`. Migrations run automatically when the backend starts.
4. Check `docker compose ps` and the readiness endpoint.
5. If the embedding model changed, run a full re-index from the dashboard or `docker compose exec backend python /app/scripts/reindex.py full`. If the extractor changed, re-extract affected documents from the dashboard and review the new versions.

Python dependencies are pinned in `backend/requirements.lock` (versions tested in development); frontend dependencies in `frontend/package-lock.json`. Run `scripts/security_scan.sh` before each release.

# 8. Security Checklist for Go-live

| Item | How |
|---|---|
| Secrets random and private | Section 3; `.env` mode 600, not in version control |
| TLS with a valid certificate | Bank certificate in docker/nginx/certs; HSTS is sent |
| Only Nginx reachable | `docker compose ps` shows published ports only for nginx; host firewall allows 443 (and 80 for redirect) |
| API documentation off | `/api/v1/docs` returns 404 |
| Metrics internal | `/metrics` returns 404 from outside |
| Administrator accounts personal | One account per person; least privilege role; review monthly |
| Backups running and restorable | Section 6 |
| Dependency scan clean | `scripts/security_scan.sh` |
| Knowledge verified | Every approved document reviewed against its original by a Knowledge Administrator |

# 9. Running on macOS (testing only)

Containers on macOS cannot use the Apple GPU, so run Ollama natively (`brew install ollama`, `ollama serve`, then pull `qwen3:8b` and `bge-m3`) and start the stack with the macOS override, which disables the Ollama containers and points the backend at the host:

```
docker compose -f docker-compose.yml -f docker-compose.mac.yml up -d --build
```

With Colima, give the virtual machine at least 4 GB (`colima start --cpu 4 --memory 4`) for the backend and databases; the model runs outside it. On a 16 GB Mac, avoid a larger VM: the model, reranker and VM together exhaust memory (observed during development: the VM stopped under memory pressure).

On a Linux server with an NVIDIA GPU and the NVIDIA Container Toolkit, add `-f docker-compose.gpu.yml`.

# 10. Troubleshooting

| Symptom | Check | Remedy |
|---|---|---|
| backend not healthy | `docker compose logs backend` | Database password mismatch (pgdata initialised with an older password: change it in PostgreSQL or recreate the volume); migrations failed |
| readiness shows ollama down | `docker compose logs ollama ollama-init` | Models not pulled yet; on macOS, native Ollama not running or not reachable at host.docker.internal |
| readiness shows reranker down | backend log "reranker" | Weights not downloaded (no egress) - seed the hfmodels volume, or set RERANKER_ENABLED=false (answers use the dense-score fallback) |
| answers say service unavailable | Ollama load and memory | Reduce LLM_MAX_CONCURRENCY or LLM_NUM_CTX; add memory or a GPU |
| 502 from Nginx | `docker compose ps` | Backend restarting; see its log |
| vectors differ from indexed chunks | dashboard Indexing | Run Incremental re-index (it also removes vectors of unapproved documents) |
