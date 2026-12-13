#!/bin/sh
# Apply database migrations before starting the API. Fails fast (container restarts) if the DB is unreachable.
set -eu
if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
  python -m alembic upgrade head
fi
exec "$@"
