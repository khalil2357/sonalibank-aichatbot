#!/usr/bin/env bash
# Back up the Docker Compose deployment: PostgreSQL (custom-format dump), the application data volume
# (collected originals, processed text, exports, reports) and a Qdrant snapshot of the live collection.
# Redis is not backed up: it holds only caches and rate-limit counters.
#
# Usage: scripts/backup.sh [backup-root]        (default: ./backups)
set -euo pipefail
cd "$(dirname "$0")/.."
COMPOSE=${COMPOSE:-docker compose}
ROOT=${1:-backups}
TS=$(date -u +%Y%m%dT%H%M%SZ)
DEST="$ROOT/$TS"
mkdir -p "$DEST"
chmod 700 "$ROOT" "$DEST"

echo "[1/3] PostgreSQL"
$COMPOSE exec -T postgres pg_dump -U sbl_app -d sbl_kb -Fc --no-owner > "$DEST/postgres.dump"

echo "[2/3] application data volume"
$COMPOSE exec -T backend tar -C /data -czf - . > "$DEST/appdata.tgz"

echo "[3/3] Qdrant snapshot"
COLL=$($COMPOSE exec -T backend curl -fsS http://qdrant:6333/aliases \
  | python3 -c "import sys,json; a=[x['collection_name'] for x in json.load(sys.stdin)['result']['aliases'] if x['alias_name']=='${QDRANT_COLLECTION_ALIAS:-sbl_kb}']; print(a[0] if a else '')")
if [ -n "$COLL" ]; then
  SNAP=$($COMPOSE exec -T backend curl -fsS -X POST "http://qdrant:6333/collections/$COLL/snapshots?wait=true" \
    | python3 -c "import sys,json; print(json.load(sys.stdin)['result']['name'])")
  $COMPOSE exec -T backend curl -fsS "http://qdrant:6333/collections/$COLL/snapshots/$SNAP" > "$DEST/qdrant-$COLL.snapshot"
  $COMPOSE exec -T backend curl -fsS -X DELETE "http://qdrant:6333/collections/$COLL/snapshots/$SNAP" > /dev/null
  echo "$COLL" > "$DEST/qdrant-collection.txt"
else
  echo "   no live collection (nothing indexed yet) - skipped"
fi

( cd "$DEST" && shasum -a 256 * > SHA256SUMS )
chmod 600 "$DEST"/*
echo "backup written to $DEST"
ls -l "$DEST"
