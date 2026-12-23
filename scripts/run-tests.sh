#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
name="lab-tests-$$"
export POSTGRES_PASSWORD="$(openssl rand -hex 32)"
docker run --rm -d --name "$name" -e POSTGRES_USER=admin -e POSTGRES_DB=testdb -e POSTGRES_PASSWORD -p 127.0.0.1::5432 postgres:15
trap 'docker stop "$name" >/dev/null' EXIT
export DB_PORT=$(docker port "$name" 5432/tcp | cut -d: -f2)
export DB_HOST=127.0.0.1 DB_NAME=testdb DB_USER=admin DB_PASSWORD="$POSTGRES_PASSWORD"
for i in {1..30}; do
  docker exec "$name" pg_isready -h 127.0.0.1 -U admin -d testdb && break
  sleep 1
done
if ! python3 -c 'import pytest, flask, psycopg2' 2>/dev/null; then
  python3 -m venv .venv
  source .venv/bin/activate
  python -m pip install -q -r requirements-dev.txt
fi
python3 -m pytest tests -v
