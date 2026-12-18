#!/bin/sh
# Starts the image's own PostgreSQL (a cluster the postgresql package created),
# makes sure the orders role and database exist, then runs the app.
set -e

VERSION=$(ls /usr/lib/postgresql | sort -n | tail -1)
CONF=/etc/postgresql/$VERSION/main

# Local connections without a password: this server only lives inside the MicroVM or container.
cat > "$CONF/pg_hba.conf" <<HBA
local all all trust
host  all all 127.0.0.1/32 trust
host  all all ::1/128 trust
HBA

pg_ctlcluster "$VERSION" main start || true
for i in $(seq 1 30); do
  if su postgres -c "psql -qAt -c 'SELECT 1'" >/dev/null 2>&1; then break; fi
  sleep 1
done

su postgres -c "psql -qAt -c \"SELECT 1 FROM pg_roles WHERE rolname = 'orders'\"" | grep -q 1 \
  || su postgres -c "psql -q -c \"CREATE ROLE orders LOGIN PASSWORD 'orders'\""
su postgres -c "psql -qAt -c \"SELECT 1 FROM pg_database WHERE datname = 'orders'\"" | grep -q 1 \
  || su postgres -c "psql -q -c \"CREATE DATABASE orders OWNER orders\""

exec python app.py
