#!/bin/sh
set -eu
unset DATABASE_URL
export PORT=8765 BASE=http://127.0.0.1:8765
export DB="$(mktemp)"
sh run.sh >server.log 2>&1 &
pid=$!
trap 'kill "$pid" || true; rm -f "$DB"' EXIT
sleep 3
kill -0 "$pid"
python smoke.py
python integration.py
python evaluate.py
if [ "${CHECK_BROWSER:-0}" = 1 ]; then make browser; fi
