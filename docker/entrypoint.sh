#!/usr/bin/env sh
set -eu

if [ "${RUN_MIGRATIONS:-0}" = "1" ]; then
  echo "[entrypoint] applying database migrations"
  alembic upgrade head
fi

if [ "$#" -eq 0 ]; then
  exec uvicorn main:app --host "${APP_HOST:-0.0.0.0}" --port "${PORT:-${APP_PORT:-8000}}"
fi

exec "$@"
