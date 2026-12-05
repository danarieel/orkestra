#!/usr/bin/env bash
# Reject secrets and personal identifiers in staged additions without printing matched values.
set -euo pipefail

cd "$(dirname "$0")/.."

python3 -m src.pii_mask --check-staged
