#!/usr/bin/env bash
# Exercise the pre-commit secret/email gate in an isolated temporary repository.
set -euo pipefail

source_root=$(cd "$(dirname "$0")/.." && pwd)
temporary_root=$(mktemp -d)
trap 'rm -rf "$temporary_root"' EXIT

repo="$temporary_root/repo"
mkdir -p "$repo/scripts" "$repo/src" "$repo/.githooks"
cp "$source_root/scripts/check-secrets.sh" "$repo/scripts/"
cp "$source_root/.githooks/pre-commit" "$repo/.githooks/"
cp "$source_root/src/pii_mask.py" "$repo/src/"

git -C "$repo" init -q
git -C "$repo" config user.name "Synthetic Test"
git -C "$repo" config user.email "12345+synthetic@users.noreply.github.com"
git -C "$repo" config core.hooksPath .githooks
chmod +x "$repo/.githooks/pre-commit" "$repo/scripts/check-secrets.sh"
env_key=LOCAL_TEST_PASSWORD
env_value=fixture-value-987654
printf '%s=%s\n' "$env_key" "$env_value" > "$repo/.env"
printf 'baseline\n' > "$repo/README.md"
git -C "$repo" add README.md
git -C "$repo" commit -qm "test: initialize isolated repository"

expect_blocked() {
  local scenario=$1
  if git -C "$repo" commit -qm "$scenario" 2>/dev/null; then
    printf 'FAIL: pre-commit accepted %s\n' "$scenario" >&2
    exit 1
  fi
  printf 'PASS: pre-commit blocked %s\n' "$scenario"
  git -C "$repo" reset -q
}

printf 'ordinary_note=fixture-value-987654\n' > "$repo/secret.txt"
git -C "$repo" add secret.txt
expect_blocked "a staged value copied from the temporary .env"

contact_user=outside.person
contact_domain=not-example.invalid
printf 'Contact: %s@%s\n' "$contact_user" "$contact_domain" > "$repo/contact.txt"
git -C "$repo" add contact.txt
expect_blocked "an unapproved email address"

printf 'Commit author: 12345+synthetic@users.noreply.github.com\n' > "$repo/allowed.txt"
git -C "$repo" add allowed.txt
git -C "$repo" commit -qm "test: allow noreply address"
printf 'PASS: pre-commit accepted a noreply address\n'

printf 'clean staged content\n' > "$repo/clean.txt"
git -C "$repo" add clean.txt
git -C "$repo" commit -qm "test: accept clean staged diff"
printf 'PASS: pre-commit accepted a clean diff\n'
