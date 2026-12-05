#!/usr/bin/env bash
# Export every n8n workflow into workflows/<name>.json.
# Validate the complete export before replacing any tracked workflow file.
set -euo pipefail

cd "$(dirname "$0")/.."

for command in docker jq; do
  command -v "$command" >/dev/null 2>&1 || {
    echo "FAIL: required command not found: $command" >&2
    exit 1
  }
done

tmp=$(mktemp -d)
remote_file="/tmp/orkestra-workflows-$(date +%s)-${BASHPID}.json"
stage=""
cleanup() {
  docker compose exec -T n8n rm -f "$remote_file" >/dev/null 2>&1 || true
  [ -z "$stage" ] || rm -rf "$stage"
  rm -rf "$tmp"
}
trap cleanup EXIT
mkdir -p "$tmp/out"

# Use a unique container path so concurrent exports cannot overwrite each other.
docker compose exec -T n8n n8n export:workflow --all --output="$remote_file" > /dev/null
docker compose cp "n8n:$remote_file" "$tmp/all.json"
jq -e 'type == "array" and length > 0' "$tmp/all.json" > /dev/null

# One file per workflow: readable slug, stable key order, volatile timestamps removed.
count=0
while IFS= read -r wf; do
  raw_name=$(jq -r '.name // empty' <<< "$wf")
  name=$(tr '[:upper:] ' '[:lower:]-' <<< "$raw_name" | tr -cd 'a-z0-9-')
  if [ -z "$name" ]; then
    raw_id=$(jq -r '.id // empty' <<< "$wf")
    name=$(tr '[:upper:] ' '[:lower:]-' <<< "$raw_id" | tr -cd 'a-z0-9-')
  fi
  if [ -z "$name" ]; then
    echo "FAIL: workflow has neither a usable name nor id" >&2
    exit 1
  fi
  if [ -e "$tmp/out/$name.json" ]; then
    echo "FAIL: workflow filename collision: $name.json" >&2
    exit 1
  fi
  jq --sort-keys 'del(.updatedAt, .createdAt, .shared)' <<< "$wf" > "$tmp/out/$name.json"
  count=$((count + 1))
done < <(jq -c '.[]' "$tmp/all.json")

[ "$count" -gt 0 ] || {
  echo "FAIL: no workflows were exported" >&2
  exit 1
}

# Reject suspicious credential fields before touching tracked exports.
if grep -qiE '"[^"]*(password|token|secret|api.?key)[^"]*"\s*:' "$tmp"/out/*.json; then
  echo "FAIL: credential-like field found in exported workflows; nothing written" >&2
  exit 1
fi

if [ -f .env ]; then
  while IFS='=' read -r key value; do
    [[ "${key^^}" =~ (PASSWORD|KEY|TOKEN|SECRET) ]] || continue
    value="${value%$'\r'}"
    [[ -z "$value" || "$value" == CHANGE_ME* ]] && continue
    if [ "${#value}" -ge 8 ] && grep -qF -- "$value" "$tmp"/out/*.json; then
      echo "FAIL: a secret value from .env was found in exported workflows; nothing written" >&2
      exit 1
    fi
  done < .env
fi

if grep -rlE '[A-Za-z0-9._-]+@[A-Za-z0-9.-]+' "$tmp"/out/*.json > /dev/null; then
  echo "FAIL: email address found in exported workflows; nothing written" >&2
  exit 1
fi

# Stage on the same filesystem and publish only after every export passes validation.
mkdir -p workflows
stage=$(mktemp -d workflows/.export.XXXXXX)
cp "$tmp"/out/*.json "$stage"/
for file in "$stage"/*.json; do
  mv -f "$file" "workflows/$(basename "$file")"
done

# Stale exports are retained by default. Pruning must be explicitly requested.
if [ "${PRUNE_STALE:-0}" = "1" ]; then
  declare -A expected=()
  for file in "$tmp"/out/*.json; do
    expected["$(basename "$file")"]=1
  done
  for file in workflows/*.json; do
    [ -e "$file" ] || continue
    name=$(basename "$file")
    if [[ -z "${expected[$name]+x}" ]]; then
      rm -- "$file"
    fi
  done
fi
rmdir "$stage"

echo "Exported $count workflow(s) to workflows/:"
find workflows -maxdepth 1 -type f -name '*.json' -printf '%f\n' | sort
git status --short workflows || true
