#!/bin/bash
# Master parts and join videos with chapters. Drafts and partial renders stay outside the series.
set -euo pipefail
cd "$(dirname "$0")/.."
exec .venv/bin/python -B scripts/stitch.py "$@"
