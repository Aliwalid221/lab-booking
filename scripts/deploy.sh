#!/usr/bin/env bash
# Builds the image, starts minikube and deploys the app:  bash scripts/deploy.sh
set -e
cd "$(dirname "$0")/.."
# keep minikube files on the big partition when it is mounted
if mountpoint -q /data && [ -d /data/minikube ]; then
  export MINIKUBE_HOME=/data/minikube
fi
docker build -t labbooking:v2 .
minikube start --driver=docker --cpus=2 --memory=2200
minikube image load labbooking:v2
kubectl config use-context minikube
bash scripts/create-db-secret.sh default
kubectl apply -f k8s/
kubectl rollout status deployment/db --timeout=240s
kubectl rollout status deployment/labbooking --timeout=240s
kubectl get pods
echo
echo "Open this address in Firefox:"
minikube service labbooking --url
