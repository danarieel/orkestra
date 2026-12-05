#!/usr/bin/env bash
# Restore both PostgreSQL databases into isolated temporary databases and validate them.
# Run while no pipeline or n8n executions are active for stable Orkestra row counts.
set -euo pipefail

cd "$(dirname "$0")/.."

app_dump=$(ls -1t backups/orkestra-*.sql.gz 2>/dev/null | head -n1 || true)
n8n_dump=$(ls -1t backups/n8n-*.sql.gz 2>/dev/null | head -n1 || true)
[ -n "$app_dump" ] || {
  echo "FAIL: no Orkestra backup found; run scripts/backup-db.sh first" >&2
  exit 1
}
[ -n "$n8n_dump" ] || {
  echo "FAIL: no n8n backup found; run scripts/backup-db.sh first" >&2
  exit 1
}

app_restore="restore_check_${BASHPID}"
n8n_restore="restore_check_n8n_${BASHPID}"

q() {
  docker compose exec -T postgres sh -c \
    'psql -U "$POSTGRES_USER" -d "$1" -v ON_ERROR_STOP=1 -tAc "$2"' \
    sh "$1" "$2"
}

drop_database() {
  q postgres "DROP DATABASE IF EXISTS \"$1\"" >/dev/null
}

cleanup() {
  drop_database "$app_restore" >/dev/null 2>&1 || true
  drop_database "$n8n_restore" >/dev/null 2>&1 || true
}
trap cleanup EXIT

for db in "$app_restore" "$n8n_restore"; do
  drop_database "$db"
  q postgres "CREATE DATABASE \"$db\"" >/dev/null
done

echo "Restoring Orkestra database from $app_dump"
gunzip -c "$app_dump" | docker compose exec -T postgres sh -c \
  'psql -U "$POSTGRES_USER" -d "$1" -v ON_ERROR_STOP=1 -q' sh "$app_restore" >/dev/null

bad=0
for table in agents pipeline_runs agent_tasks; do
  actual=$(q orkestra "SELECT count(*) FROM $table")
  restored=$(q "$app_restore" "SELECT count(*) FROM $table")
  if [ "$actual" = "$restored" ]; then
    echo "ok:   Orkestra.$table = $actual"
  else
    echo "DIFF: Orkestra.$table live=$actual restored=$restored"
    bad=1
  fi
done

echo "Restoring n8n database from $n8n_dump"
gunzip -c "$n8n_dump" | docker compose exec -T postgres sh -c \
  'psql -U "$POSTGRES_USER" -d "$1" -v ON_ERROR_STOP=1 -q' sh "$n8n_restore" >/dev/null

for table in workflow_entity credentials_entity execution_entity; do
  exists=$(q "$n8n_restore" \
    "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public' AND table_name = '$table'")
  if [ "$exists" = "1" ]; then
    echo "ok:   n8n.$table restored"
  else
    echo "FAIL: n8n.$table is missing from the restored database"
    bad=1
  fi
done

if [ "$bad" -eq 0 ]; then
  echo "restore-check: OK (Orkestra and n8n backups restored successfully)"
else
  echo "restore-check: FAIL" >&2
  exit 1
fi
