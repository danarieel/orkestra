#!/usr/bin/env bash
# Export n8n workflows safely; validate all files before updating tracked exports.
set -euo pipefail

cd "$(dirname "$0")/.."

for command in docker jq python3; do
  command -v "$command" >/dev/null 2>&1 || {
    echo "FAIL: required command not found: $command" >&2
    exit 1
  }
done

tmp=$(mktemp -d)
remote_file=""
stage=""
cleanup() {
  if [ -n "${remote_file}" ]; then
    docker compose exec -T n8n sh -c 'rm -f "$1"' sh "$remote_file" >/dev/null 2>&1 || true
  fi
  [ -z "$stage" ] || rm -rf -- "$stage"
  rm -rf -- "$tmp"
}
trap cleanup EXIT

mkdir -p "$tmp/out"
remote_file=$(docker compose exec -T n8n mktemp /tmp/orkestra-workflows.XXXXXX)
docker compose exec -T n8n n8n export:workflow --all --output="$remote_file" >/dev/null
docker compose cp "n8n:$remote_file" "$tmp/all.json"
jq -e 'type == "array" and length > 0' "$tmp/all.json" >/dev/null

count=0
while IFS= read -r workflow; do
  raw_name=$(jq -r '.name // empty' <<< "$workflow")
  name=$(tr '[:upper:] ' '[:lower:]-' <<< "$raw_name" | tr -cd 'a-z0-9-')
  if [ -z "$name" ]; then
    raw_id=$(jq -r '.id // empty' <<< "$workflow")
    name=$(tr '[:upper:] ' '[:lower:]-' <<< "$raw_id" | tr -cd 'a-z0-9-')
  fi
  if [ -z "$name" ]; then
    echo "FAIL: workflow has no usable name or id" >&2
    exit 1
  fi
  if [ -e "$tmp/out/$name.json" ]; then
    echo "FAIL: workflow filename collision: $name.json" >&2
    exit 1
  fi
  jq -e 'type == "object" and (.nodes | type == "array")' <<< "$workflow" >/dev/null
  jq --sort-keys 'del(.updatedAt, .createdAt, .shared)' <<< "$workflow" > "$tmp/out/$name.json"
  count=$((count + 1))
done < <(jq -c '.[]' "$tmp/all.json")

[ "$count" -gt 0 ] || {
  echo "FAIL: no workflows exported" >&2
  exit 1
}

python3 -m src.pii_mask --check-files "$tmp"/out/*.json

# Publish only after every workflow has passed structural and security checks.
stage=$(mktemp -d workflows/.export.XXXXXX)
cp -- "$tmp"/out/*.json "$stage"/
for file in "$stage"/*.json; do
  mv -f -- "$file" "workflows/$(basename "$file")"
done

# Removing stale exports is destructive and therefore opt-in.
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
stage=""

echo "Exported $count workflow(s):"
find workflows -maxdepth 1 -type f -name '*.json' -printf '%f\n' | sort
