#!/usr/bin/env bash
set -euo pipefail

required_files=(
  AGENTS.md
  CODEX.md
  docs/PRODUCT/PRODUCT_CONSTITUTION.md
  docs/ADLC/IMPLEMENTATION_PLAN.md
  docs/ADLC/PHASE_0_HANDOFF.md
  .devcontainer/devcontainer.json
  .devcontainer/post-create.sh
)

for path in "${required_files[@]}"; do
  if [[ ! -f "$path" ]]; then
    echo "Missing required foundation file: $path" >&2
    exit 1
  fi
done

python3 -m json.tool .devcontainer/devcontainer.json >/dev/null
bash -n .devcontainer/post-create.sh scripts/verify-foundation.sh

if [[ -f services/api/requirements-dev.txt ]]; then
  echo "Python development dependencies declared."
else
  echo "No Python application dependencies declared; dependency installation is skipped."
fi

if [[ -f apps/web/package.json ]]; then
  if [[ ! -f apps/web/package-lock.json ]]; then
    echo "Web manifest requires a committed package-lock.json for reproducible setup." >&2
    exit 1
  fi
  echo "Web application dependencies declared with a lockfile."
else
  echo "No web application manifest declared; dependency installation is skipped."
fi

echo "Foundation validation passed. No application test suite is present yet."
