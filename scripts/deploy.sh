#!/usr/bin/env bash
# Builds the image, starts minikube and deploys the app:  bash scripts/deploy.sh
set -eo pipefail
cd "$(dirname "$0")/.."
# keep minikube files on the big partition when it is mounted
if mountpoint -q /data && [ -d /data/minikube ]; then
  export MINIKUBE_HOME=/data/minikube
fi
docker build -t labbooking:v2 .
minikube start --driver=docker --cpus=2 --memory=2200
minikube image load labbooking:v2
kubectl config use-context minikube
kubectl create namespace stage3 --dry-run=client -o yaml | kubectl apply -f -
bash scripts/create-db-secret.sh stage3
kubectl -n stage3 apply -f k8s/02-postgres.yaml
sed 's/nodePort: 30080/nodePort: 30083/' k8s/03-app.yaml | kubectl -n stage3 apply -f -
kubectl -n stage3 rollout status deployment/db --timeout=240s
kubectl -n stage3 rollout status deployment/labbooking --timeout=240s
kubectl -n stage3 get pods
echo
echo "Open this address in Firefox:"
minikube service -n stage3 labbooking --url
