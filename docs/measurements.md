# Table 7 field notes

Measured on 23 December 2026 in a single Ubuntu 24.04 VMware guest with two vCPUs and about 3.8 GiB RAM. See [the results](table7.csv). The stages ran side by side. These observations describe this lab environment. Do not infer cold-boot times or a general ranking from one trial.

## Web restart

Leave storage, proxies and orchestration running. On this test machine the four endpoints used the VM address on ports 15001, 15002, 15003 and 30080. Stop only the web tier using systemctl --user stop lab-vm, docker stop lab-demo-web, or scale the web Deployment to zero in the selected namespace. Wait for pod deletion and record the failed request. Start the monotonic timer immediately before the inverse command and stop it on the first HTTP 200 containing Dashboard. Sleep 250 ms between failed attempts, with a two-second request timeout. Restore two replicas after each K3s test. Do not conduct this availability test during the live demo.

## Disk allocation

Use du -sk on the selected directories. Native web dependencies and source used 22204 + 60 KiB. The image used 41524 + 100 KiB in /usr/local/lib/python3.11/site-packages and /app. Count a shared image once per model. For PostgreSQL sum /usr/lib/postgresql (or its extracted equivalent) and the data directory. Native used 44580 + 72196 KiB including the two native databases, Docker 42672 + 47620, and stage3 42672 + 47680. Divide totals by 1024. The sample excludes other OS layers, cluster, proxy and runtime overhead.

## Idle memory

Read after the restart trials, with no load generator. Native MemoryCurrent readings in bytes for Gunicorn, Nginx and PostgreSQL were 39108608, 1802240 and 22495232. Docker stats reported 52.95 and 10.57 MiB. K3s crictl stats -o json reported stage3 working sets of 29589504, 55058432 and 58560512 bytes. Hybrid web containers used 54972416 and 55132160 bytes plus native PostgreSQL. Charge the shared native server to each relevant model. These accounting methods differ and exclude cluster overhead. Four-copy effort for VM and Docker is an operational estimate. Both Kubernetes scale-outs were exercised.

## Recovery

With four web replicas, delete exactly one pod, poll /bookings?student=322001 for the confirmed badge for 18 seconds and compare pod names after replacement. Each namespace returned 37 successes in 37 samples in the rehearsal. This does not guarantee zero downtime under other loads.
