#!/bin/sh
# Print one hash of a worktree's content: HEAD, tracked changes and untracked files (ignored files excluded).
# Usage: fingerprint.sh FOLDER
cd "$1" || exit 2
git rev-parse --verify -q HEAD >/dev/null || { echo "not a git worktree with a commit: $1" >&2; exit 2; }
{
  git rev-parse HEAD
  git diff --binary HEAD
  git ls-files -oz --exclude-standard | xargs -0 shasum
} | shasum | cut -d' ' -f1
