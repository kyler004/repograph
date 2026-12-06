#!/usr/bin/env sh
set -eu

if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
  echo "Running Alembic database migrations..."
  alembic upgrade head
fi

exec "$@"
