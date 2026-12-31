#!/usr/bin/env bash
# In a checkout or in the standalone X1 source bundle. Requires uv and a real EDGAR contact.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
export PYTHONPATH="$PWD/src"
exec uv run --no-project --python 3.12 --with numpy==2.5.5 --with jsonschema==4.25.1 \
  --with python-dotenv==1.2.4 \
  python experiments/ai/x1_pilot/preflight.py "$@"
