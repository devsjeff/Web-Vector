#!/usr/bin/env sh
# Start Web-Vector. Everything is done by scripts/launch.mjs.
cd "$(dirname "$0")" || exit 1
if ! command -v node >/dev/null 2>&1; then
  echo "Node.js 20 or newer is required: https://nodejs.org" >&2
  exit 1
fi
exec node scripts/launch.mjs start "$@"
