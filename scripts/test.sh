#!/usr/bin/env bash
set -euo pipefail

VENV_DIR="${VENV_DIR:-.venv}"
if [ -d "${VENV_DIR}" ]; then
  # shellcheck disable=SC1090
  source "${VENV_DIR}/bin/activate"
fi

if ! command -v pytest >/dev/null 2>&1; then
  echo "[test] pytest not found. Run 'make install' or install pytest in your environment." >&2
  exit 1
fi

pytest --maxfail=1 -q "$@"
