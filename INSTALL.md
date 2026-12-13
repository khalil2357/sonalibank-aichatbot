# Installation Guide

Step-by-step instructions to run the Sonali Bank AI Chatbot from a fresh clone. Every step is a
copy-paste command with a check that tells you whether it worked, so a person or an automated agent can
follow it top to bottom. Run all commands from the repository root unless a step says otherwise.

Two ways to run it:

- **A. Native development setup** (macOS or Linux): best for development and testing. Section 1 onwards.
- **B. Docker Compose**: production-style stack behind an Nginx TLS proxy. Section 9.

---

## 0. Requirements

| Component | Version | Used for |
|---|---|---|
| Python | 3.12 (not 3.13+, several wheels are not yet available) | Backend API, pipeline, tests |
| Node.js | 22 or newer | Frontend build and dev server |
| PostgreSQL | 15 or newer | Documents, versions, records, conversations, audit log |
| Redis | 7 or newer | Rate limits, answer cache, sessions |
| Qdrant | 1.12 or newer (Docker image) | Vector index |
| Ollama | 0.4 or newer | Local LLM (`qwen3:8b`) and embeddings (`bge-m3`) |
| uv | any recent | Python virtual environment and installs |

Hardware: at least 16 GB RAM and about 15 GB free disk (the models take about 7 GB). Apple Silicon or an
NVIDIA GPU is strongly recommended; on CPU only, answers take minutes.

Check what is installed:

```bash
python3.12 --version; node --version; psql --version; redis-server --version; ollama --version; docker --version; uv --version
```

macOS (Homebrew) installs the missing pieces with:

```bash
brew install python@3.12 node postgresql@17 redis ollama uv
brew services start postgresql@17 && brew services start redis && brew services start ollama
```

Ubuntu/Debian: install `postgresql`, `redis-server` and `docker.io` with apt, Node 22 from NodeSource,
Ollama with `curl -fsSL https://ollama.com/install.sh | sh` and uv with
`curl -LsSf https://astral.sh/uv/install.sh | sh`.

---

## 1. Configure the environment

```bash
cp .env.example .env
```

Edit `.env` and set at least these two values (never commit `.env`; it is git-ignored):

```bash
# generate values
openssl rand -hex 32     # use as JWT_SECRET
openssl rand -hex 16     # use as POSTGRES_PASSWORD
```

On a 16 GB machine also set `RERANKER_ENABLED=false` (the reranker model needs about 2 GB of extra RAM).

Check: `grep -E '^(JWT_SECRET|POSTGRES_PASSWORD)=' .env` shows two lines, neither containing `change-me`.

---

## 2. Create the databases

The application connects as the role `sbl_app` to the database `sbl_kb`; tests use `sbl_test`.
Use the same password you put in `POSTGRES_PASSWORD`:

```bash
PW=$(grep '^POSTGRES_PASSWORD=' .env | cut -d= -f2 | awk '{print $1}')
psql -d postgres -c "CREATE ROLE sbl_app LOGIN PASSWORD '$PW';"
psql -d postgres -c "CREATE DATABASE sbl_kb OWNER sbl_app;"
psql -d postgres -c "CREATE DATABASE sbl_test OWNER sbl_app;"
```

On Linux run these as the postgres superuser (`sudo -u postgres psql ...`).

Check: `psql "postgresql://sbl_app:$PW@localhost:5432/sbl_kb" -c 'select 1'` prints `1`.

---

## 3. Start Qdrant and pull the models

```bash
docker run -d --name sbl-qdrant-dev -p 127.0.0.1:6333:6333 -v sbl_qdrant_dev:/qdrant/storage qdrant/qdrant:v1.20.3
ollama pull qwen3:8b
ollama pull bge-m3
```

Check: `curl -s localhost:6333/readyz` prints `all shards are ready`, and `ollama list` shows both models.

---

## 4. Install the backend

```bash
uv venv -p 3.12 .venv
uv pip install --python .venv/bin/python -r backend/requirements.txt -r backend/requirements-dev.txt
# optional, only when RERANKER_ENABLED=true:
uv pip install --python .venv/bin/python -r backend/requirements-reranker.txt
```

Apply the database schema:

```bash
(cd backend && ../.venv/bin/alembic upgrade head)
```

Check: `(cd backend && ../.venv/bin/alembic current)` ends with `(head)`.

Create the first administrator. It prompts for a password (at least 12 characters, from at least 3 of:
lower case, upper case, digits, symbols). For unattended setups pass it through the environment instead:

```bash
.venv/bin/python scripts/create_admin.py --username admin --role super_admin
# non-interactive: SBL_ADMIN_PASSWORD='...' .venv/bin/python scripts/create_admin.py --username admin --role super_admin
```

---

## 5. Start the backend

```bash
cd backend && ../.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Keep it running in its own terminal. It does not auto-reload: restart it after backend code changes.

Check (in another terminal):

```bash
curl -s localhost:8000/api/v1/health/ready
# {"status":"ok","checks":{"postgres":"ok","redis":"ok","qdrant":"ok","ollama":"ok","reranker":"disabled"}}
```

Interactive API documentation is at http://localhost:8000/api/v1/docs while `ENABLE_API_DOCS=true`.

---

## 6. Start the frontend

```bash
cd frontend && npm ci && npm run dev
```

- Customer chat (floating assistant): http://localhost:5173/
- Knowledge dashboard: http://localhost:5173/admin (sign in with the account from step 4)

The dev server proxies `/api` to the backend on port 8000.

---

## 7. Load knowledge

A fresh clone has an empty knowledge base: the chatbot refuses every question until documents are
collected, **verified by an administrator** and indexed. Raw downloads are not stored in Git.

1. Collect public pages from the official website (respects robots.txt, about 2 seconds between requests):

   ```bash
   .venv/bin/python scripts/collect.py --max-pages 300
   ```

2. Optional: import contributor-supplied branch, ATM and deposit-rules JSON files (any of the three
   options; see the script header for the expected fields). Without `--approve` they wait in the queue:

   ```bash
   .venv/bin/python scripts/import_contributor_data.py --branches path/to/data.json --atms path/to/atm-data.json --deposit path/to/deposit-rules.json
   ```

3. Open http://localhost:5173/admin, review each pending document against its original and approve it.
   Approved documents are indexed automatically. Only approved content is ever answered.

4. Rebuild the index manually if needed:

   ```bash
   .venv/bin/python scripts/reindex.py full
   ```

Check: the dashboard overview shows approved documents and indexed chunks greater than zero, and a question
such as "What is the routing number of Bagerhat branch?" in the chat returns a cited answer.

---

## 8. Run the tests

```bash
HF_HUB_OFFLINE=1 .venv/bin/python -m pytest tests/unit tests/security tests/integration
(cd frontend && npm run lint && npm run build)
```

Integration tests need PostgreSQL (`sbl_test`), Redis, Qdrant and Ollama running; they skip with a reason
if a dependency is down. Further measurements:

```bash
.venv/bin/python scripts/evaluate_rag.py     # bilingual answer-quality evaluation
.venv/bin/python scripts/benchmark.py        # latency and concurrency
scripts/security_scan.sh                     # pip-audit, npm audit, bandit, secret grep
```

---

## 9. Docker Compose (production-style)

```bash
cp .env.example .env                 # set JWT_SECRET, POSTGRES_PASSWORD, REDIS_PASSWORD, PUBLIC_ORIGIN
scripts/gen_dev_cert.sh              # self-signed certificate for local TLS (use a real one in production)
docker compose up -d --build                                  # Linux with CPU
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --build   # Linux with NVIDIA GPU
docker compose -f docker-compose.yml -f docker-compose.mac.yml up -d --build   # macOS (uses the host's Ollama)
docker compose exec backend python scripts/create_admin.py --username admin --role super_admin
```

Open https://localhost:8443. Backup, restore, monitoring and upgrades are described in
[docs/DEPLOYMENT_GUIDE.md](docs/DEPLOYMENT_GUIDE.md).

---

## 10. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `health/ready` shows `qdrant: error` | Qdrant container not running: `docker start sbl-qdrant-dev` |
| `health/ready` shows `ollama: error` | Start Ollama (`ollama serve` or `brew services start ollama`) and pull both models |
| Every answer says verified information is not available | Nothing approved and indexed yet: see section 7 |
| An answer does not change after new documents are approved | Answers are cached per index version; approving re-indexes automatically, otherwise run `redis-cli incr sbl:index_version` |
| Backend changes have no effect | Uvicorn runs without auto-reload: restart it |
| Out-of-memory or very slow answers on 16 GB | Set `RERANKER_ENABLED=false` and close other heavy applications |
| `pip install` fails on Python 3.13+ | Use Python 3.12 (`uv venv -p 3.12 .venv`) |
| Playwright cannot find a browser | Use the installed Chrome: `chromium.launch(channel="chrome")` |
