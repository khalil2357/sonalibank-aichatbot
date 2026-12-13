#!/usr/bin/env bash
# Restore a backup made by scripts/backup.sh into the running Compose deployment.
# PostgreSQL and the data volume are restored from the backup; the vector index is then rebuilt from the
# approved documents in PostgreSQL (a full re-index), so the index is always consistent with the database.
# Pass --qdrant-snapshot to restore the Qdrant snapshot instead of re-embedding.
#
# Usage: scripts/restore.sh <backup-dir> [--qdrant-snapshot]
# This REPLACES the current database contents. It asks for confirmation unless RESTORE_CONFIRM=yes.
set -euo pipefail
cd "$(dirname "$0")/.."
COMPOSE=${COMPOSE:-docker compose}
SRC=${1:?usage: scripts/restore.sh <backup-dir> [--qdrant-snapshot]}
MODE=${2:-}
[ -f "$SRC/postgres.dump" ] || { echo "no postgres.dump in $SRC"; exit 1; }
( cd "$SRC" && shasum -a 256 -c SHA256SUMS ) || { echo "checksum verification failed"; exit 1; }

if [ "${RESTORE_CONFIRM:-}" != "yes" ]; then
  read -r -p "This replaces the database and data volume of the running deployment. Type 'restore' to continue: " ans
  [ "$ans" = "restore" ] || { echo "aborted"; exit 1; }
fi

echo "[1/4] stopping the API"
$COMPOSE stop backend

echo "[2/4] PostgreSQL"
$COMPOSE exec -T postgres psql -U sbl_app -d postgres -v ON_ERROR_STOP=1 \
  -c "DROP DATABASE IF EXISTS sbl_kb WITH (FORCE);" -c "CREATE DATABASE sbl_kb OWNER sbl_app;"
$COMPOSE exec -T postgres pg_restore -U sbl_app -d sbl_kb --no-owner --exit-on-error < "$SRC/postgres.dump"

echo "[3/4] application data volume"
$COMPOSE run --rm --no-deps -T --entrypoint sh backend -c "find /data -mindepth 1 -delete && tar -C /data -xzf -" < "$SRC/appdata.tgz"

$COMPOSE up -d backend
for i in $(seq 1 60); do
  $COMPOSE exec -T backend curl -fsS http://127.0.0.1:8000/api/v1/health >/dev/null 2>&1 && break; sleep 5
done

echo "[4/4] vector index"
if [ "$MODE" = "--qdrant-snapshot" ] && [ -f "$SRC/qdrant-collection.txt" ]; then
  COLL=$(cat "$SRC/qdrant-collection.txt")
  $COMPOSE exec -T backend curl -fsS -X POST "http://qdrant:6333/collections/$COLL/snapshots/upload?priority=snapshot" \
    -F "snapshot=@-" < "$SRC/qdrant-$COLL.snapshot" > /dev/null
  $COMPOSE exec -T backend curl -fsS -X POST http://qdrant:6333/collections/aliases -H 'Content-Type: application/json' \
    -d "{\"actions\":[{\"create_alias\":{\"collection_name\":\"$COLL\",\"alias_name\":\"${QDRANT_COLLECTION_ALIAS:-sbl_kb}\"}}]}" > /dev/null
  echo "   restored snapshot $COLL"
else
  $COMPOSE exec -T backend python /app/scripts/reindex.py full
fi
echo "restore complete"
