#!/bin/sh
# Start the local MAID / Paremiology app.
cd "$(dirname "$0")"
exec python3 serve.py --host 0.0.0.0 --port "${PORT:-8017}"
