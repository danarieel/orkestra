#!/usr/bin/env bash
# Restore both databases into uniquely named temporary databases and verify their contents.
# Run while no pipeline or n8n executions are active for stable row-count comparisons.
set -euo pipefail

cd "$(dirname "$0")/.."

app_dump=$(find backups -maxdepth 1 -type f -name 'orkestra-*.sql.gz' -printf '%T@ %p\\n' 2>/dev/null | sort -nr | head -n1 | cut -d' ' -f2- || true)
n8n_dump=$(find backups -maxdepth 1 -type f -name 'n8n-*.sql.gz' -printf '%T@ %p\\n' 2>/dev/null | sort -nr | head -n1 | cut -d' ' -f2- || true)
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
app_created=0
n8n_created=0

query() {
  docker compose exec -T postgres sh -c \
    'psql -U "$POSTGRES_USER" -d "$1" -v ON_ERROR_STOP=1 -tAc "$2"' \
    sh "$1" "$2"
}

cleanup() {
  if [ "$app_created" -eq 1 ]; then
    query postgres "DROP DATABASE IF EXISTS $app_restore" >/dev/null 2>&1 || true
  fi
  if [ "$n8n_created" -eq 1 ]; then
    query postgres "DROP DATABASE IF EXISTS $n8n_restore" >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT

for database in "$app_restore" "$n8n_restore"; do
  exists=$(query postgres "SELECT 1 FROM pg_database WHERE datname = '$database'")
  if [ "$exists" = "1" ]; then
    echo "FAIL: temporary database already exists: $database" >&2
    exit 1
  fi
done

query postgres "CREATE DATABASE $app_restore" >/dev/null
app_created=1
query postgres "CREATE DATABASE $n8n_restore" >/dev/null
n8n_created=1

echo "Restoring Orkestra backup"
gzip -t "$app_dump"
gunzip -c "$app_dump" | docker compose exec -T postgres sh -c \
  'psql -U "$POSTGRES_USER" -d "$1" -v ON_ERROR_STOP=1 -q' sh "$app_restore" >/dev/null

bad=0
for table in agents pipeline_runs agent_tasks; do
  actual=$(query orkestra "SELECT count(*) FROM $table")
  restored=$(query "$app_restore" "SELECT count(*) FROM $table")
  if [ "$actual" = "$restored" ]; then
    echo "ok: Orkestra.$table = $restored"
  else
    echo "DIFF: Orkestra.$table live=$actual restored=$restored"
    bad=1
  fi
done

echo "Restoring n8n backup"
gzip -t "$n8n_dump"
gunzip -c "$n8n_dump" | docker compose exec -T postgres sh -c \
  'psql -U "$POSTGRES_USER" -d "$1" -v ON_ERROR_STOP=1 -q' sh "$n8n_restore" >/dev/null

for table in workflow_entity credentials_entity execution_entity; do
  exists=$(query "$n8n_restore" \
    "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public' AND table_name = '$table'")
  if [ "$exists" != "1" ]; then
    echo "FAIL: n8n.$table is missing from restored database"
    bad=1
    continue
  fi

  actual=$(query n8n "SELECT count(*) FROM $table")
  restored=$(query "$n8n_restore" "SELECT count(*) FROM $table")
  if [ "$actual" = "$restored" ]; then
    echo "ok: n8n.$table = $restored"
  else
    echo "DIFF: n8n.$table live=$actual restored=$restored"
    bad=1
  fi
done

if [ "$bad" -eq 0 ]; then
  echo "restore-check: OK (Orkestra and n8n)"
else
  echo "restore-check: FAIL" >&2
  exit 1
fi
