#!/usr/bin/env bash
# Configure the repository-managed Git hooks. Safe to run repeatedly.
set -euo pipefail

root=$(git rev-parse --show-toplevel)
cd "$root"

chmod +x .githooks/pre-commit scripts/*.sh
git config core.hooksPath .githooks

printf 'Git hooks configured: %s\n' "$(git config --get core.hooksPath)"
printf 'Executable permissions applied to .githooks/pre-commit and scripts/*.sh\n'
