#!/usr/bin/env bash
set -euo pipefail

# Copy env if missing
[ ! -f ".env" ] && cp .env.example .env

pip install -r requirements.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000