#!/bin/bash
# Usage: scripts/build.sh <series | series/id> [...]  (see --help for rebuild and offline options)
set -euo pipefail
cd "$(dirname "$0")/.."
exec .venv/bin/python -B scripts/build.py "$@"
