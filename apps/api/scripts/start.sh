#!/bin/sh
# Container entrypoint: migrate (retrying while a suspended Neon database wakes), then serve.
set -e
n=0
until alembic upgrade head; do
  n=$((n + 1))
  if [ "$n" -ge 6 ]; then
    echo "alembic upgrade failed after $n attempts" >&2
    exit 1
  fi
  echo "alembic upgrade failed; retrying in 5s ($n/6)" >&2
  sleep 5
done
# One worker on purpose: the inbound quiet-period timers and background runs live in this process.
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --workers 1
