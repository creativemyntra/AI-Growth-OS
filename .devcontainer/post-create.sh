#!/usr/bin/env bash
set -euo pipefail
python -m pip install --upgrade pip
if [ -f services/api/requirements-dev.txt ]; then python -m pip install -r services/api/requirements-dev.txt; fi
if [ -f apps/web/package.json ]; then cd apps/web && npm install; fi
