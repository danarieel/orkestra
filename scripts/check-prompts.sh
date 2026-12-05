#!/usr/bin/env bash
# Verify that the prompt builder files in prompts/ match the Code nodes in the exported workflows.
# Run after ./scripts/export-workflows.sh. Exit code 1 means the repository and n8n have drifted apart.
set -euo pipefail

cd "$(dirname "$0")/.."

status=0

check() {
  local file=$1 workflow=$2 node=$3
  if jq -e --arg node "$node" --rawfile code "$file" \
    '[.nodes[] | select(.name == $node) | (.parameters.jsCode | rtrimstr("\n")) == ($code | rtrimstr("\n"))] | any' \
    "$workflow" > /dev/null; then
    echo "OK    $node ($workflow) matches $file"
  else
    echo "DRIFT $node ($workflow) differs from $file"
    status=1
  fi
}

check prompts/analyst-prompt.js  workflows/pipeline-v0.json "Analyst prompt"
check prompts/reviewer-prompt.js workflows/pipeline-v0.json "Reviewer prompt"
check prompts/reviewer-prompt.js workflows/reviewer-v0.json "Reviewer input"

check prompts/audit-mask.js workflows/pipeline-v0.json "Mask input"
check prompts/audit-mask.js workflows/pipeline-v0.json "Mask dispatcher audit"
check prompts/audit-mask.js workflows/pipeline-v0.json "Mask analyst audit"
check prompts/audit-mask.js workflows/pipeline-v0.json "Mask reviewer audit"
check prompts/audit-mask.js workflows/pipeline-v0.json "Mask dispatcher failure"
check prompts/audit-mask.js workflows/pipeline-v0.json "Mask analyst failure"
check prompts/audit-mask.js workflows/pipeline-v0.json "Mask reviewer failure"
check prompts/audit-mask.js workflows/error-handler.json "Mask error"
check prompts/audit-mask.js workflows/dispatcher-v0.json "Mask input"
check prompts/audit-mask.js workflows/dispatcher-v0.json "Mask dispatcher audit"
check prompts/dispatcher-validate.js workflows/pipeline-v0.json "Check Dispatcher"
check prompts/dispatcher-validate.js workflows/dispatcher-v0.json "Check Dispatcher"

exit "$status"