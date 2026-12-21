# SUTech Lab Booking (CET322 project, Education theme)

A small web service where students book university labs.
Flask (Python) + PostgreSQL. Same image runs on Docker and Kubernetes.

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
