#!/usr/bin/env bash
# Export every n8n workflow into workflows/<name>.json (one file per workflow).
# Refuses to write anything if the word "password" or a secret value from .env is found.
set -euo pipefail

cd "$(dirname "$0")/.."

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/out"

# Export inside the container, then copy the file out (stdout is polluted by n8n log lines).
docker compose exec -T n8n n8n export:workflow --all --output=/tmp/all.json > /dev/null
docker compose cp n8n:/tmp/all.json "$tmp/all.json"
jq -e 'type == "array" and length > 0' "$tmp/all.json" > /dev/null

# One file per workflow: readable name, stable key order, volatile timestamps removed.
count=0
while IFS= read -r wf; do
  name=$(jq -r '.name' <<< "$wf" | tr '[:upper:] ' '[:lower:]-' | tr -cd 'a-z0-9-')
  [ -n "$name" ] || name=$(jq -r '.id' <<< "$wf")
  jq --sort-keys 'del(.updatedAt, .createdAt, .shared)' <<< "$wf" > "$tmp/out/$name.json"
  count=$((count + 1))
done < <(jq -c '.[]' "$tmp/all.json")

# Secret checks run on the temporary copy, so nothing is written to the repository on failure.
if grep -qi 'password' "$tmp"/out/*.json; then
  echo "!!! the word 'password' found in exported workflows, nothing written"
  exit 1
fi
if [ -f .env ]; then
  while IFS= read -r value; do
    [ -z "$value" ] && continue
    if grep -qF -- "$value" "$tmp"/out/*.json; then
      echo "!!! a secret value from .env found in exported workflows, nothing written"
      exit 1
    fi
  done < <(grep -E 'PASSWORD|KEY' .env | cut -d= -f2-)
fi

# Check for email addresses in exported workflows
if grep -rlE '[A-Za-z0-9._-]+@[A-Za-z0-9.-]+' "$tmp"/out/*.json > /dev/null; then
  echo "!!! email found in exported workflows, nothing written"
  exit 1
fi

mkdir -p workflows
rm -f workflows/*.json
cp "$tmp"/out/*.json workflows/

echo "Exported $count workflow(s) to workflows/:"
ls -1 workflows
git status --short workflows || true
