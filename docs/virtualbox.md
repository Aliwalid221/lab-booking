# VirtualBox and Minikube reproduction path

This is an alternative setup for a fresh host. The current video shows Minikube in a VMware guest. These instructions use VirtualBox as an alternative hypervisor. Run these steps on the host with virtualization enabled, outside the existing VMware guest.

1. Create an Ubuntu 24.04 VM in VirtualBox. A suggested allocation is 4 vCPUs, 8 GiB RAM and 40 GiB disk. Use NAT for downloads and a second host-only adapter for host browser access. Record the host-only address from ip -br -4 addr. Limit the demo to your own private network.
2. Install Docker, Nginx, Python and PostgreSQL as described in the README. Complete the native and Docker stages. Use the Minikube instructions below in place of K3s, keeping the two deployment namespaces separate.
3. From the project root, build and load the application. Install kubectl and minikube first. Keep the same terminal open.

```bash
docker build -t labbooking:v2 .
minikube start --driver=docker --cpus=2 --memory=3000
kubectl config use-context minikube
minikube image load labbooking:v2
kubectl create namespace stage3
bash scripts/create-db-secret.sh stage3
kubectl -n stage3 apply -f k8s/
kubectl -n stage3 rollout status deployment/labbooking
kubectl -n stage3 get pods,svc
minikube service -n stage3 labbooking --url
kubectl -n stage3 scale deploy/labbooking --replicas=4
kubectl -n stage3 rollout status deploy/labbooking
kubectl -n stage3 scale deploy/labbooking --replicas=2
```

For hybrid, use the same VM database server used for Stage 1. Create a dedicated database and role for hybrid, or use the labvm role and database to share Stage 1 data. Set PostgreSQL listen_addresses to loopback and the VM host-only address, allow only the Minikube node address returned by minikube ip with a /32 SCRAM rule in pg_hba.conf, and restart the PostgreSQL service. Confirm the node can reach that address. Adapt routing to the lab network with the TA if needed.

```bash
read -rp 'VM host-only IP: ' VM_IP
read -rsp 'Password for labvm: ' PASS; echo
printf %s "$PASS" | kubectl -n default create secret generic db-credentials --from-file=POSTGRES_PASSWORD=/dev/stdin --from-literal=POSTGRES_USER=labvm --from-literal=POSTGRES_DB=labvm
unset PASS
sed -e "s/value: db$/value: $VM_IP/" -e 's/nodePort: 30080/nodePort: 30084/' k8s/03-app.yaml | kubectl -n default apply -f -
kubectl -n default rollout status deploy/labbooking
kubectl -n default get pods,svc
minikube service -n default labbooking --url
```

For host access, run kubectl -n default port-forward --address "$VM_IP" service/labbooking 15004:80 in a separate terminal with VM_IP set. This binds to one selected pod. For deletion and load-balancing tests use the Service URL from inside the VM and keep the host port-forward out of the measurement. Show the two Ready pods, record a synthetic booking, delete one selected web pod and check its replacement and the booking again.
