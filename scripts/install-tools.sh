#!/usr/bin/env bash
# Installs kubectl and minikube. Run once:  bash scripts/install-tools.sh
set -e
sudo snap install kubectl --classic || true
if ! command -v minikube >/dev/null 2>&1; then
  curl -L -o /tmp/minikube https://storage.googleapis.com/minikube/releases/latest/minikube-linux-amd64
  size=$(stat -c%s /tmp/minikube)
  if [ "$size" -lt 10000000 ]; then
    echo "Download failed (file is only $size bytes). Check the internet connection."
    rm -f /tmp/minikube
    exit 1
  fi
  sudo install /tmp/minikube /usr/local/bin/minikube
  rm -f /tmp/minikube
fi
minikube version
kubectl version --client
