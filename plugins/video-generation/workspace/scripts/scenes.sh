#!/bin/bash
# One scene authoring round. For examples run scripts/scenes.sh --help.
set -euo pipefail
cd "$(dirname "$0")/.."
exec python3 -B scripts/scenes.py "$@"
