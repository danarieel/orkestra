#!/usr/bin/env bash
# Reject secrets and personal identifiers in staged additions without printing matched values.
set -euo pipefail

cd "$(dirname "$0")/.."

python3 -m src.pii_mask --check-staged

email_pattern='[[:alnum:]._%+-]+@[[:alnum:].-]+(\.[[:alpha:]]{2,})?'
while IFS= read -r file; do
  case "$file" in
    LICENSE|.env.example)
      continue
      ;;
  esac

  added_lines=$(git diff --cached --unified=0 --no-ext-diff --no-color -- "$file" \
    | grep -E '^\+[^+]' \
    | sed 's/^+//' || true)

  while IFS= read -r email; do
    email_lc=$(printf '%s' "$email" | tr '[:upper:]' '[:lower:]')
    case "$email_lc" in
      *@users.noreply.github.com|*@example.com|*@example.org|*@example.net|user@host|user@localhost)
        continue
        ;;
    esac
    printf 'FAIL: unapproved email address detected in staged file %s\n' "$file" >&2
    exit 1
  done < <(grep -Eo "$email_pattern" <<< "$added_lines" || true)
done < <(git diff --cached --name-only --diff-filter=ACMRT)
