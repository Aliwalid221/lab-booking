#!/usr/bin/env bash
# One-time setup on the Ubuntu VM. Requires PostgreSQL 16 binaries.
set -euo pipefail
umask 077
root="$HOME/.local/share/lab-booking"
mkdir -p "$root" "$HOME/.config/systemd/user"
chmod 700 "$root"
cd "$root"
bin=/usr/lib/postgresql/16/bin
if [[ -x "$root/pg/usr/lib/postgresql/16/bin/postgres" ]]; then
  bin="$root/pg/usr/lib/postgresql/16/bin"
  export LD_LIBRARY_PATH="$root/pg/usr/lib/x86_64-linux-gnu"
fi
[[ ! -e data && ! -e db.env ]] || { echo "Database already initialized. Refusing to overwrite."; exit 1; }
gateway=$(docker inspect lab-k3s -f '{{.NetworkSettings.Networks.bridge.Gateway}}')
node=$(docker inspect lab-k3s -f '{{.NetworkSettings.Networks.bridge.IPAddress}}')
[[ -n "$gateway" && -n "$node" ]]
"$bin/initdb" -D data --auth-local=peer --auth-host=scram-sha-256 --locale=C.UTF-8
cat >> data/postgresql.conf <<CONF
listen_addresses = '$gateway'
port = 55432
unix_socket_directories = '$root'
jit = off
shared_buffers = '64MB'
CONF
echo "host mydb labapp $node/32 scram-sha-256" >> data/pg_hba.conf
cat > "$HOME/.config/systemd/user/lab-postgres.service" <<UNIT
[Unit]
Description=Lab Booking PostgreSQL on Ubuntu
StartLimitIntervalSec=0
[Service]
Type=simple
Environment=LD_LIBRARY_PATH=$root/pg/usr/lib/x86_64-linux-gnu
ExecStart=$bin/postgres -D $root/data
Restart=on-failure
RestartSec=5
KillSignal=SIGINT
[Install]
WantedBy=default.target
UNIT
systemctl --user daemon-reload
systemctl --user enable --now lab-postgres
for i in {1..20}; do
  "$bin/pg_isready" -h "$root" -p 55432 -d postgres && break
  sleep 1
done
password=$(openssl rand -hex 32)
"$bin/psql" -X -v ON_ERROR_STOP=1 -h "$root" -p 55432 -d postgres <<SQL
CREATE ROLE labapp LOGIN PASSWORD '$password';
CREATE DATABASE mydb OWNER labapp;
SQL
printf 'DB_HOST=%s\nDB_PORT=55432\nDB_USER=labapp\nDB_NAME=mydb\nDB_PASSWORD=%s\n' "$gateway" "$password" > db.env
