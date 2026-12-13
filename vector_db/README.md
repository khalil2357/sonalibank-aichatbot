# vector_db/

Qdrant stores one 1024-dimension vector (bge-m3, L2-normalised, cosine distance) per indexed chunk of an
**approved** document version, with payload `document_id`, `version`, `chunk_index`, `category`, `language`,
`title`, `source_url`, `source_type`, `last_verified_at`, `publication_date`, `text`.

- The application always queries the alias `sbl_kb` (`QDRANT_COLLECTION_ALIAS`). A full re-index builds a new
  collection `sbl_kb_vN` and switches the alias atomically, so queries never see a half-built index.
- Point ids are `uuid5(document_id, version, chunk_index)`, so re-indexing is idempotent.
- PostgreSQL is the source of truth: every vector hit is checked against approved, indexed chunks before use, and an
  incremental index job deletes vectors of documents that are no longer approved.
- In Docker Compose the data lives in the named volume `qdrantdata`; this folder is not used at runtime and holds
  documentation only. In local development Qdrant runs in the container `sbl-qdrant-dev` (volume `sbl_qdrant_dev`).

Rebuild from the database at any time: `python scripts/reindex.py full`. Backups: `scripts/backup.sh` takes a Qdrant
snapshot; `scripts/restore.sh` re-indexes from PostgreSQL by default.
