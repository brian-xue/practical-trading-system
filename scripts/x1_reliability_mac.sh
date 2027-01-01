#!/usr/bin/env bash
# Local cache only. Nothing is installed, published or requested from an API.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
unset PTS_AI_EVAL_ALLOW_PAID UV_ENV_FILE OPENAI_API_KEY ANTHROPIC_API_KEY GOOGLE_API_KEY GEMINI_API_KEY
export PYTHONPATH="$PWD/src"
exec uv run --offline --no-project --no-env-file --python 3.12 --with numpy==2.5.5 \
  --with jsonschema==4.25.1 --with python-dotenv==1.2.4 \
  python experiments/ai/x1_pilot/reliability_run.py "$@"
