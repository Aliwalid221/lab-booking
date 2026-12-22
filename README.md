# SUTech Lab Booking (CET322 project, Education theme)

A small web service where students book university labs.
Flask (Python) + PostgreSQL. Same image runs on Docker and Kubernetes.

## Hybrid deployment on Ubuntu

The two Flask replicas run in K3s inside the lab-k3s Docker container.
PostgreSQL 16 runs directly on the same Ubuntu VM as a user service.
The application connects to the Docker bridge gateway on port 55432.
This single-VM setup demonstrates hybrid hosting and shares one failure domain.

After migration, start the existing installation after signing in with:

```bash
bash scripts/start-hybrid.sh
```

Open http://localhost:30080. Check the database with
`systemctl --user status lab-postgres`. The Kubernetes db deployment should
show 0/0 and labbooking should show 2/2. Do not apply k8s/ or run deploy.sh
on this cluster after migration. Those files point to the old database.

### One-time migration on another VM

Requires the original running deployment in the default namespace on
lab-k3s, the matching kubectl context, the default Docker bridge, a user
systemd session, OpenSSL and PostgreSQL 16 server and client binaries
in /usr/lib/postgresql/16/bin or ~/.local/share/lab-booking/pg/usr/lib/postgresql/16/bin.
Check that the K3s node and bridge addresses will remain stable.
Run these once during a maintenance window. The second script pauses the app.

```bash
bash scripts/setup-vm-db.sh
bash scripts/migrate-hybrid.sh
```

The scripts keep data, a pre-migration dump and private db.env under
~/.local/share/lab-booking outside Git. Kubernetes uses the lab-vm-db Secret.
The original db-data volume is a snapshot of the earlier state. Back up the
current VM database before any rollback. Switching back without synchronizing
would hide bookings created after migration. If the node address changes,
update the permitted address in data/pg_hba.conf and restart lab-postgres.

## Files
| File | Purpose |
|---|---|
| `app.py` | Flask application (routes, validation, DB access) |
| `schema.sql` | Database structure (tables, constraints, indexes, seed data) |
| `templates/`, `static/` | GUI (HTML + CSS, no external libraries) |
| `tests/` | 46 automated test cases (pytest) |
| `Dockerfile` | Builds image `labbooking:v2` (gunicorn) |
| `k8s/` | Secret, PVC, database, app (2 replicas), Services |

## Database structure
- `students` (university_id unique, email unique, format checks)
- `labs` (name unique, capacity 1-200)
- `time_slots` (4 fixed slots, end > start)
- `bookings` (FKs to the three tables, status confirmed/cancelled)
  - partial unique index: one active booking per lab + date + slot
  - partial unique index: one active booking per student + date + slot
  - cancelled rows stay for history and free the slot again

## Run with Docker (Stage 2)
```bash
docker build -t labbooking:v2 .
docker network create appnet
docker volume create dbdata
docker run -d --name db --network appnet -e POSTGRES_USER=admin -e POSTGRES_PASSWORD=secret -e POSTGRES_DB=mydb -v dbdata:/var/lib/postgresql/data postgres:15
docker run -d --name app --network appnet -p 5000:5000 labbooking:v2
```
Open http://localhost:5000

## Run the tests
```bash
docker run -d --name testdb -e POSTGRES_USER=admin -e POSTGRES_PASSWORD=secret -e POSTGRES_DB=testdb -p 5432:5432 postgres:15
sleep 8
python3 -m venv venv && . venv/bin/activate
pip install -r requirements-dev.txt
pytest tests -v
```
The tests delete bookings and students, so always use the separate `testdb`.

## Run on Kubernetes (Stage 3)
```bash
minikube start --driver=docker
minikube image load labbooking:v2
kubectl apply -f k8s/
kubectl get pods -w
minikube service labbooking --url
```
Demos: `kubectl scale deployment labbooking --replicas=4`,
`kubectl delete pod <name>` (self-healing), refresh the page and watch
the "served by" name in the footer change between pods.

## Shortcut scripts (fewer commands to type)
```bash
bash scripts/install-tools.sh   # kubectl + minikube (once)
bash scripts/deploy.sh          # build, start minikube, deploy, print the URL
bash scripts/run-tests.sh       # test database + pytest
```
