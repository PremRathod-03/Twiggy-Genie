#!/bin/sh
set -eu
cd "$(dirname "$0")"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:$PATH"
if ! command -v uv >/dev/null; then echo 'Install uv first'; exit 1; fi
uv sync --locked
if [ ! -f data/dishes.json ]; then uv run python seed.py; fi
echo "Open http://127.0.0.1:8765 and select Try a fresh demo"
exec uv run sh run.sh
