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

report_cli() {
  local cli="$1"
  local version="installed"
  if command -v "$cli" >/dev/null 2>&1; then
    if command -v timeout >/dev/null 2>&1; then
      version="$(timeout 5 "$cli" --version 2>/dev/null | head -n 1 | tr -d '\r' || true)"
    else
      version="$("$cli" --version 2>/dev/null | head -n 1 | tr -d '\r' || true)"
    fi
    if [ -z "$version" ]; then
      version="installed"
    fi
    echo "  [ok] ${cli}: ${version}"
  else
    echo "  [missing] ${cli} (optional)"
  fi
}

echo "Optional agent/GitHub CLI readiness (presence and version only; no credentials inspected):"
for cli in gh codex claude agy; do
  report_cli "$cli"
done

echo "Development environment setup complete. Application dependencies are installed when their manifests exist."
