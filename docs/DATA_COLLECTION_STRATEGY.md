---
title: Data Collection Strategy
subtitle: Sonali Bank Local AI Banking Chatbot and Knowledge Management System
doc_id: SBL-AICB-DCS-001
version: 1.1
status: Issued with release 1.0
date: 13 December 2026
prepared_by: Naorin Islam Rupon (Intern), with engineering assistance
classification: Internal - Project Documentation
history:
  - 1.0 | 13 December 2026 | Design baseline for implementation | Project team
  - 1.1 | 13 December 2026 | Updated to match the implemented system | Project team
---

Document: SBL-AICB-DCS-001, version 1.0. Traces to SRS FR-COL, FR-PROC, FR-KB.

# 1. Scope and Authority

Only publicly accessible content on `www.sonalibank.com.bd` and documents explicitly approved by the project supervisor are collected. No authenticated areas, no customer data, no internal systems. The collector identifies itself as `SonaliBankKB-Collector/1.0 (+authorised knowledge-base project)`.

# 2. Robots and Politeness

robots.txt on 13 December 2026 disallowed `/main.php`, `/SonaliHome.php`, `/agentbanking/index.php`, `/innovation/index.html`, `/feedback/*`. The collector parses robots.txt at the start of every run (Python `urllib.robotparser`) and records `skipped_robots` events. Notices and circulars are published under `/feedback/index.php/all_notices/...`, so they are **not crawled**; an administrator may download approved circulars by hand and add them with **manual import**, recording the original URL. Requests are serialised per host with a 2-second minimum delay, 30-second timeout, 3 retries with back-off for 5xx/timeouts, and a page cap per run (default 300).

# 3. Discovery

1. Seed URLs (`data/metadata/seed_urls.json`): home page plus known product, loan, card, remittance, digital banking, schedule-of-charges, interest-rate, branch and ATM pages.
2. Breadth-first link following on allow-listed hosts to depth 2, skipping non-HTML/PDF extensions, fragments, `mailto:`, `tel:`, `javascript:` and Cloudflare email-protection links.
3. Relevance filter: URL path or anchor text must match category keywords (deposit, savings, scheme, loan, advance, card, remittance, branch, atm, charges, rate, digital, banking, app, sheba, wallet, faq, policy, islami) or be a PDF linked from a relevant page. Corporate pages (board, tenders, recruitment, auctions, financial statements) are excluded.

# 4. Storage and Provenance

- Raw bytes are written to `data/raw/<type>/<sha256>.<ext>`. Because the file name is the content hash, an original is never overwritten; a changed page produces a new file.
- `data/metadata/sources.json`: per URL — category hint, last status, ETag/Last-Modified, list of versions `{sha256, path, collected_at, publication_date}`.
- `data/metadata/collection_logs.json`: append-only list of runs with every event.
- `data/metadata/verification.json`: export of verification decisions from the database (who, when, status).

# 5. Change Detection and Incremental Runs

Conditional requests use stored `ETag`/`Last-Modified`. On 200, the SHA-256 is compared with the latest version: equal → `unchanged`; different → `new_version` (document re-enters pending as a new version). Duplicates across URLs are detected by hash (exact) and by normalised-text similarity ≥ 0.95 (near).

# 6. Categorisation and Structuring

Rules on URL path, title and text assign one of deposit, loan, service, branch, atm, faq, policy, general; administrators can correct the category. Structured JSON records are produced only for fields that can be read from the source (e.g. product name, interest rate table rows, eligibility bullet lists, branch name/address/district). Any field not found is `null`. Every record carries: `id`, `category`, `title`, `description`, structured fields, `source_url`, `source_type`, `publication_date`, `collected_at`, `last_verified_at`, `verification_status`, `document_version`.

# 7. Quality Checks

Reported in `data/reports/data_quality_report.pdf`: extraction status per document, image-only PDFs, empty pages, duplicates, missing publication dates, records with all-null structured fields, injection-suspect flags, per-category counts, language distribution.

# 8. Manual Import

`scripts/import_document.py --file <path> --category <c> --title <t> [--source-url <u>] [--publication-date YYYY-MM-DD]` or the dashboard upload. PDFs are validated (signature, size ≤ 25 MB), hashed, stored like collected files and enter as pending.

# 9. Things the Collector Will Not Do

Bypass robots.txt or rate limits; submit forms; log in; follow off-site links; collect personal data; fabricate missing values.
