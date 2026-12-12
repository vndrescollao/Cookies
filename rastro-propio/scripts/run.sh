#!/usr/bin/env bash
# Arranca Rastro propio en http://localhost:8000
set -euo pipefail
cd "$(dirname "$0")/.."
if [ ! -d .venv ]; then
  python3 -m venv .venv
  .venv/bin/pip install -q --upgrade pip
  .venv/bin/pip install -q -r requirements.txt
fi
[ -f .env ] || { cp .env.example .env; echo "Creé .env: pega tu ANTHROPIC_API_KEY ahí y vuelve a correr."; exit 1; }
exec .venv/bin/uvicorn rastro.api.main:app --reload --port 8000
