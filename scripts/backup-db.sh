#!/usr/bin/env bash
# Бэкап баз orkestra и n8n в backups/*.sql.gz, хранит последние KEEP штук на базу.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
KEEP="${KEEP:-7}"
mkdir -p backups
ts=$(date +%Y%m%d-%H%M%S)
for db in orkestra n8n; do
  out="backups/${db}-${ts}.sql.gz"
  if ! docker compose exec -T postgres sh -c "pg_dump -U \"\$POSTGRES_USER\" $db" | gzip > "$out"; then
    rm -f "$out"; echo "FAIL: дамп $db не удался" >&2; exit 1
  fi
  gzip -t "$out" || { rm -f "$out"; echo "FAIL: архив $db повреждён" >&2; exit 1; }
  echo "ok: $out ($(du -h "$out" | cut -f1))"
  ls -1t backups/${db}-*.sql.gz | tail -n +$((KEEP + 1)) | xargs -r rm --
done
