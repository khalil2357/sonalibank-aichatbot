# data/

Everything the knowledge base is built from and produces. Only **public** information from Sonali Bank PLC's
official website (and documents uploaded by knowledge administrators) is stored here. No customer data,
credentials or private banking records are collected.

| Path | Contents | Written by | In git |
|---|---|---|---|
| `raw/website/`, `raw/pdf/` | Original files exactly as downloaded, named by SHA-256 of their bytes. Never modified or overwritten; a changed page is a new file | `scripts/collect.py` | no (regenerable, large) |
| `raw/circulars/`, `raw/public_documents/`, `raw/faq/` | Originals uploaded through the dashboard, also content-addressed | upload API | no |
| `processed/extracted_text/<sha>.json` | Extraction result: status, error, page count, tables | ingest | no |
| `processed/cleaned_text/<sha>.txt` | Normalised text (Unicode NFC, Bangla-aware whitespace and line cleaning) | ingest | no |
| `processed/chunks/<document_id>.jsonl` | The indexed chunks of each approved document (text, point id, version) | `scripts/build_knowledge_outputs.py` | no |
| `processed/embeddings/manifest.json` | Embedding model, dimension, collection and point count. The vectors live in Qdrant | same | no |
| `structured/*.json` | Approved structured records (deposits, loans, services, branches, ATMs, FAQ, policies), each validated against the JSON Schema in `backend/app/schemas/knowledge.py` | same (`export_structured`) | yes |
| `metadata/seed_urls.json` | Start addresses for the collector | maintained by hand / dashboard | yes |
| `metadata/sources.json` | Every source address, its status and all stored versions with hashes and timestamps | collector | yes |
| `metadata/collection_logs.json` | Per-run event log: fetched, unchanged, skipped (with reason, including robots.txt) and failed | collector | yes |
| `metadata/verification.json` | Verification status of every document | export | yes |
| `reports/collection_report.pdf`, `reports/data_quality_report.pdf` | Collection and data-quality reports with figures computed from the database | `scripts/build_knowledge_outputs.py` | yes |
| `reports/knowledge/*.pdf` | Categorised knowledge documents (Deposit, Loan, Services, Policies, Branch Directory, ATM Directory, FAQ) generated from approved records only | same | yes |
| `reports/evaluation/`, `reports/benchmark/`, `reports/security/` | AI evaluation, performance benchmark and security scan results | `scripts/evaluate_rag.py`, `scripts/benchmark.py`, `scripts/security_scan.sh` | yes |

## Rules

1. Originals are immutable. Re-collection writes a new content-addressed file and a new document version; it never overwrites.
2. Nothing reaches the assistant until a Knowledge Administrator approves it. Pending, rejected and archived content is excluded from retrieval and from every export in `structured/` and `reports/knowledge/`.
3. Missing values stay `null` ("Not stated in source" in the PDFs). They are never estimated.
4. The collector honours robots.txt. Pages under disallowed paths (for example the branch list behind `/feedback/`) are not collected; such content can only be added by uploading an official copy.

## Regenerating the outputs

```
.venv/bin/python scripts/collect.py              # collect (robots.txt, 2 s delay, allow-listed hosts)
# review and approve in the dashboard
.venv/bin/python scripts/build_knowledge_outputs.py
```
