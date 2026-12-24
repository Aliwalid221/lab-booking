# SUTech Lab Booking

Students check lab availability, make reservations and cancel them. Flask serves the interface. PostgreSQL enforces one active reservation per lab and per student in each slot. Use only synthetic data on a private lab network. This teaching app has no login or access control.

## Three-minute demo

[Download the Minikube video (MP4)](https://raw.githubusercontent.com/Aliwalid221/lab-booking/main/docs/CET322-D6-Minikube.mp4) · [English subtitles (SRT)](docs/CET322-D6-Minikube.srt)

The video shows the native Ubuntu app, Docker persistence, Minikube scaling from two to four replicas and a hybrid pod replacement. The hybrid booking remained confirmed in all 37 checks during a separate four-replica rehearsal.

![Four lab booking deployments](docs/minikube-architecture.png)

One warm restart per web tier, timed to the first successful dashboard request with the database and infrastructure already running, gave the following results.

| Native VM | Docker | Minikube | Hybrid |
|---|---|---|---|
| 0.31 s | 0.79 s | 8.05 s | 7.32 s |

The live demo uses VMware and Minikube. See the [VirtualBox and Minikube setup](docs/virtualbox.md) for a fresh guest. The earlier K3s experiment has its own [Table 7](docs/table7.csv), [measurement notes](docs/measurements.md) and [diagram](docs/architecture.png).

## Existing Ubuntu demo

These commands start the already provisioned machine. No deployment scripts are needed. Sign into the Ubuntu desktop first.

```bash
export PATH="$HOME/.local/bin:$PATH"
minikube start
kubectl config use-context minikube
docker start lab-demo-db lab-demo-web
systemctl --user start lab-postgres lab-vm lab-nginx lab-stage3.socket lab-web.socket
kubectl -n stage3 get deploy
kubectl -n default get deploy
```

Open the VM address with ports 15001 (native), 15002 (Docker), 15003 (Minikube) or 30080 (hybrid). Check /ready on each. The default namespace contains the hybrid web pods. They connect to PostgreSQL on the VM at 192.168.49.1 port 55432 using lab-vm-db. The stage3 namespace keeps its own database pod and PVC. Never apply the whole k8s directory in default. The backed-up K3s cluster should stay stopped.

For the hybrid demo alone, omit the docker start command and start just lab-postgres, lab-stage3.socket and lab-web.socket after Minikube starts. To stop both Minikube deployments while retaining data:

```bash
systemctl --user stop lab-web.socket lab-web.service lab-stage3.socket lab-stage3.service
minikube stop
```

Stop lab-postgres only when the native VM app is also stopped. Never use minikube delete for normal shutdown. The forwarders expect the original node IP 192.168.49.2. If addresses change, check minikube ip, the VM bridge listener, PostgreSQL access rule and socket proxy targets.

## Clean Ubuntu 24.04 installation

Use a private VM network. Install the following tools on a fresh guest, with Docker Engine available to your user. Install kubectl and Minikube with scripts/install-tools.sh if needed. A new Docker group membership only applies after signing back in.

```bash
sudo apt update
sudo apt install -y git curl openssl nginx postgresql-16 postgresql-client-16 python3-venv docker.io
sudo systemctl enable --now docker postgresql nginx
sudo usermod -aG docker "$USER"
```

After signing in again:

```bash
git clone https://github.com/Aliwalid221/lab-booking.git
cd lab-booking
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
ip -br -4 addr
read -rp 'Private VM IPv4: ' VM_IP
```

### 1. Native VM

Create the lab database once. Choose an individual password at the prompt. The clean installation uses the packaged PostgreSQL server on 5432. The measured VM used an extracted PostgreSQL 16 installation on 55432 and a Unix socket. Both use the same application code.

```bash
sudo -u postgres createuser --pwprompt labvm
sudo -u postgres createdb -O labvm labvm
printf 'server { listen %s:15001; location / { proxy_set_header Host $http_host; proxy_pass http://127.0.0.1:15011; } }\n' "$VM_IP" | sudo tee /etc/nginx/conf.d/labbooking.conf
sudo nginx -t && sudo systemctl reload nginx
read -rsp 'Password for labvm: ' DB_PASSWORD; echo
export DB_PASSWORD
DB_HOST=127.0.0.1 DB_PORT=5432 DB_NAME=labvm DB_USER=labvm SECRET_KEY="$(openssl rand -hex 32)" gunicorn -b 127.0.0.1:15011 app:app
```

Leave Gunicorn running. Visit http://VM_IP:15001 from the host using the private IP. In another terminal return to the project and set VM_IP again.

### 2. Docker

```bash
read -rp 'Private VM IPv4: ' VM_IP
docker build -t labbooking:v2 .
docker network create lab-demo
docker volume create lab-demo-data
export POSTGRES_PASSWORD="$(openssl rand -hex 32)"
docker run -d --name lab-demo-db --network lab-demo -v lab-demo-data:/var/lib/postgresql/data -e POSTGRES_USER=admin -e POSTGRES_DB=mydb -e POSTGRES_PASSWORD postgres:15
export DB_PASSWORD="$POSTGRES_PASSWORD" SECRET_KEY="$(openssl rand -hex 32)"
docker run -d --name lab-demo-web --network lab-demo -e DB_HOST=lab-demo-db -e DB_PASSWORD -e SECRET_KEY -p "$VM_IP:15002:5000" labbooking:v2
unset DB_PASSWORD SECRET_KEY POSTGRES_PASSWORD
```

Create a booking at port 15002. Run docker restart lab-demo-db and wait for docker exec lab-demo-db pg_isready -U admin -d mydb. Refresh the booking list. Keep the volume and existing containers for subsequent starts.

### 3. Kubernetes

For Minikube use the [separate setup](docs/virtualbox.md). To reproduce the K3s demo on a fresh VM use the following commands. The dedicated kubeconfig avoids changing existing contexts. The node requires privileged Docker on this trusted lab VM. Stage 3 uses port 30083 because the hybrid service will use 30080.

```bash
docker run -d --name lab-k3s --privileged -v lab-k3s-data:/var/lib/rancher/k3s -p 127.0.0.1:6443:6443 -p 127.0.0.1:30080:30080 -p "$VM_IP:15003:30083" -p "$VM_IP:30080:30080" rancher/k3s:v1.34.3-k3s1 server --disable=traefik,metrics-server,servicelb
mkdir -p ~/.kube
umask 077
export KUBECONFIG="$HOME/.kube/lab-k3s"
until docker exec lab-k3s kubectl get nodes; do sleep 3; done
docker exec lab-k3s cat /etc/rancher/k3s/k3s.yaml > "$KUBECONFIG"
kubectl get nodes
for image in postgres:15 labbooking:v2; do
  docker save "$image" | docker exec -i lab-k3s ctr -n k8s.io images import --local --platform linux/amd64 -
done
kubectl create namespace stage3
bash scripts/create-db-secret.sh stage3
kubectl -n stage3 apply -f k8s/02-postgres.yaml
sed 's/nodePort: 30080/nodePort: 30083/' k8s/03-app.yaml | kubectl -n stage3 apply -f -
kubectl -n stage3 rollout status deployment/labbooking
kubectl -n stage3 get pods,svc,pvc
```

This x86-64 recipe publishes ports at container creation. The original guest uses systemd socket forwarders instead. The Secret example is a template only. The creation script generates the live password locally. Retain the Secret alongside the volume.

### 4. Hybrid

For a fresh default namespace, first create the migration source. The migration copies default, leaving the stage3 demo separate. Keep KUBECONFIG set in this terminal.

```bash
bash scripts/create-db-secret.sh default
kubectl -n default apply -f k8s/
kubectl -n default rollout status deployment/labbooking
curl -fsS http://localhost:30080/ready
```

Add a synthetic booking through the browser before the migration. The next two scripts are **one-time provisioning**, never routine startup. The target is a new user-managed PostgreSQL 16 instance at the Docker bridge gateway on port 55432. On a clean install the native Stage 1 database is on the same VM with a separate instance. The existing demonstration shares one server across two databases. Use a stable bridge address and node IP. The migration briefly pauses the app. It checks all four tables and preserves a dump and the old volume.

```bash
bash scripts/setup-vm-db.sh
bash scripts/migrate-hybrid.sh
kubectl get deployments
kubectl exec deploy/labbooking -- printenv DB_HOST DB_PORT
curl -fsS http://localhost:30080/ready
```

Check the booking again and use the same kubeconfig in future terminals. Back up the current database before any rollback. The original volume lacks later bookings. Regenerate the allowed node IP in the native pg_hba.conf if Docker assigns another address. Keep the private data directory ~/.local/share/lab-booking outside Git.

### Live scale and recovery

```bash
kubectl -n default scale deployment/labbooking --replicas=4
kubectl -n default rollout status deployment/labbooking
kubectl -n default get pods
read -rp 'One web pod chosen by the TA: ' POD
kubectl -n default delete pod "$POD" --wait=false
kubectl -n default get pods -w
```

Refresh the booking list during the replacement. Stop watching with Ctrl+C. Restore two replicas with kubectl -n default scale deployment/labbooking --replicas=2.

### Isolated tests

Run bash scripts/run-tests.sh on a machine with Docker and Python venv support. Never point the tests at a demo database. Fixtures clear bookings and students before each test. The suite has 38 cases and 46 parameterized runs.
