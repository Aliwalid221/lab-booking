#!/usr/bin/env bash
# One-time cutover from the original K3s deployment.
set -euo pipefail
umask 077
export PATH="$HOME/.local/bin:$PATH"
root="$HOME/.local/share/lab-booking"
cd "$root"
export PATH="$root/pg/usr/lib/postgresql/16/bin:/usr/lib/postgresql/16/bin:$PATH"
export LD_LIBRARY_PATH="$root/pg/usr/lib/x86_64-linux-gnu"
export PGTZ=UTC PGHOST="$root" PGPORT=55432 PGDATABASE=mydb
[[ $(psql -XAtc "SELECT count(*) FROM pg_tables WHERE schemaname='public'") == 0 ]]
[[ $(kubectl get deploy db -o jsonpath='{.status.readyReplicas}') == 1 ]]
[[ $(kubectl get deploy labbooking -o jsonpath='{.spec.replicas}') == 2 ]]
kubectl create secret generic lab-vm-db --from-env-file=db.env
backup="k3s-$(date +%Y%m%d-%H%M%S).dump"
resume() { kubectl scale deploy/labbooking --replicas=2; }
trap resume EXIT
kubectl scale deploy/labbooking --replicas=0
kubectl wait --for=delete pod -l app=labbooking --timeout=90s
kubectl exec deploy/db -- pg_dump -U admin -d mydb -Fc > "$backup"
pg_restore --exit-on-error --single-transaction --no-owner --no-acl --role=labapp -d mydb "$backup"
for table in labs time_slots students bookings; do
  sql="COPY (SELECT * FROM $table ORDER BY id) TO STDOUT"
  src=$(kubectl exec deploy/db -- env PGTZ=UTC psql -Xq -U admin -d mydb -c "$sql" | sha256sum)
  dst=$(psql -Xq -c "$sql" | sha256sum)
  [[ "$src" == "$dst" ]] || { echo "Mismatch: $table"; exit 1; }
  echo "Verified $table"
done
kubectl set env deployment/labbooking --from=secret/lab-vm-db
resume
trap - EXIT
kubectl rollout status deployment/labbooking --timeout=120s
curl --retry 5 --retry-all-errors -fsS http://localhost:30080/ready
kubectl scale deployment/db --replicas=0
echo "Preserved $root/$backup and the db-data PVC."
