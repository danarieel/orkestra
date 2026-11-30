#!/usr/bin/env bash
# Проверка восстановления: свежий дамп orkestra разворачивается во временную базу,
# число строк в ключевых таблицах сравнивается с боевой базой. Запускать, когда нет активных запусков.
set -euo pipefail
cd "$(dirname "$0")/.."
f=$(ls -1t backups/orkestra-*.sql.gz 2>/dev/null | head -n1 || true)
[ -n "$f" ] || { echo "FAIL: нет бэкапов, сначала scripts/backup-db.sh" >&2; exit 1; }

q() { docker compose exec -T postgres sh -c "psql -U \"\$POSTGRES_USER\" -d $1 -tAc \"$2\""; }
drop() { q postgres "DROP DATABASE IF EXISTS restore_check" >/dev/null; }
trap drop EXIT

drop
q postgres "CREATE DATABASE restore_check" >/dev/null
gunzip -c "$f" | docker compose exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d restore_check -v ON_ERROR_STOP=1 -q' >/dev/null

bad=0
for t in agents pipeline_runs agent_tasks; do
  a=$(q orkestra "SELECT count(*) FROM $t")
  b=$(q restore_check "SELECT count(*) FROM $t")
  if [ "$a" = "$b" ]; then echo "ok:   $t = $a"; else echo "DIFF: $t боевая=$a восстановленная=$b"; bad=1; fi
done
[ "$bad" = 0 ] && echo "restore-check: OK ($f)" || { echo "restore-check: FAIL" >&2; exit 1; }
