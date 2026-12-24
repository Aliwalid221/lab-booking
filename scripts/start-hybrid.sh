#!/usr/bin/env bash
# Routine startup after the one-time migration.
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"
if [[ -e "$HOME/.config/systemd/user/lab-web.socket" ]] && kubectl config get-contexts minikube -o name 2>/dev/null | grep -qx minikube; then
  minikube start
  kubectl config use-context minikube
  systemctl --user start lab-postgres lab-web.socket lab-stage3.socket
else
  docker start lab-k3s
  systemctl --user start lab-postgres
fi
for i in {1..60}; do
  if curl -fs --max-time 3 http://localhost:30080/ready; then
    kubectl get deploy
    exit 0
  fi
  sleep 2
done
systemctl --user status lab-postgres --no-pager
kubectl get pods
exit 1
