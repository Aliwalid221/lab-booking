#!/usr/bin/env bash
# Starts a test database and runs the 46 tests:  bash scripts/run-tests.sh
set -e
cd "$(dirname "$0")/.."
docker rm -f testdb >/dev/null 2>&1 || true
docker run -d --name testdb -e POSTGRES_USER=admin -e POSTGRES_PASSWORD=secret \
  -e POSTGRES_DB=testdb -p 5432:5432 postgres:15
sleep 10
python3 -m venv venv
. venv/bin/activate
pip install -q flask psycopg2-binary tzdata pytest
pytest tests -v
