#!/usr/bin/env bash
# Create private, validated backups of both PostgreSQL databases.
# Pruning old backups is destructive and must be explicitly enabled.
set -euo pipefail

cd "$(dirname "$0")/.."
umask 077

mkdir -p backups
timestamp=$(date +%Y%m%d-%H%M%S)
temporary_files=()

cleanup() {
  for file in "${temporary_files[@]}"; do
    rm -f -- "$file"
  done
}
trap cleanup EXIT

for database in orkestra n8n; do
  output="backups/${database}-${timestamp}-${BASHPID}.sql.gz"
  temporary=$(mktemp --suffix=.sql.gz "backups/.${database}.XXXXXX")
  temporary_files+=("$temporary")

  if ! docker compose exec -T postgres sh -c \
    'pg_dump -U "$POSTGRES_USER" --no-owner --no-acl "$1"' sh "$database" \
    | gzip -c > "$temporary"; then
    echo "FAIL: backup of ${database} failed" >&2
    exit 1
  fi

  if ! gzip -t "$temporary"; then
    echo "FAIL: backup archive for ${database} is corrupt" >&2
    exit 1
  fi

  mv -- "$temporary" "$output"
  echo "ok: ${output} ($(du -h "$output" | cut -f1))"
done

if [ "${PRUNE_BACKUPS:-0}" = "1" ]; then
  KEEP="${KEEP:-7}"
  if [[ ! "$KEEP" =~ ^([1-9][0-9]{0,2}|1000)$ ]]; then
    echo "FAIL: KEEP must be between 1 and 1000" >&2
    exit 1
  fi

  for database in orkestra n8n; do
    mapfile -t existing < <(ls -1t -- "backups/${database}-"*.sql.gz 2>/dev/null || true)
    for ((index = KEEP; index < ${#existing[@]}; index++)); do
      rm -f -- "${existing[index]}"
    done
  done
fi
