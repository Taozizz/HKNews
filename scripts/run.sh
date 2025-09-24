#!/usr/bin/env bash
set -euo pipefail

VENV_DIR="${VENV_DIR:-.venv}"
if [ -d "${VENV_DIR}" ]; then
  # shellcheck disable=SC1090
  source "${VENV_DIR}/bin/activate"
fi

if [ -f agent/cli.py ]; then
  python -m agent.cli run "$@"
else
  echo "[run] Agent entrypoint (agent/cli.py) not found. Replace this stub when the CLI is implemented." >&2
  exit 1
fi
