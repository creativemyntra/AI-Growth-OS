#!/usr/bin/env bash
set -euo pipefail

if [ -f services/api/requirements-dev.txt ]; then
  python -m pip install -r services/api/requirements-dev.txt
fi

if [ -f apps/web/package.json ]; then
  if [ -f apps/web/package-lock.json ]; then
    npm --prefix apps/web ci
  else
    echo "apps/web/package.json exists without package-lock.json; refusing a non-reproducible install." >&2
    exit 1
  fi
fi

echo "Development environment setup complete. Application dependencies are installed when their manifests exist."
