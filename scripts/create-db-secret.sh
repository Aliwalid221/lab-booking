#!/usr/bin/env bash
# Run once per namespace before deploying a fresh database.
set -euo pipefail
ns=${1:-default}
if [[ -n "$(kubectl -n "$ns" get secret db-credentials --ignore-not-found -o name)" ]]; then
  echo "Keeping the existing db-credentials Secret in $ns"
  exit 0
fi
openssl rand -hex 32 | tr -d '\n' | kubectl -n "$ns" create secret generic db-credentials \
  --from-file=POSTGRES_PASSWORD=/dev/stdin --from-literal=POSTGRES_USER=admin --from-literal=POSTGRES_DB=mydb
