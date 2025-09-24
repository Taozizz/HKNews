#!/usr/bin/env bash
set -euo pipefail

VENV_DIR="${VENV_DIR:-.venv}"
if [ -d "${VENV_DIR}" ]; then
  # shellcheck disable=SC1090
  source "${VENV_DIR}/bin/activate"
fi

if ! command -v ruff >/dev/null 2>&1; then
  echo "[lint] ruff not found. Run 'make install' or install ruff in your environment." >&2
  exit 1
fi

if ! command -v black >/dev/null 2>&1; then
  echo "[lint] black not found. Run 'make install' or install black in your environment." >&2
  exit 1
fi

ruff check agent tools tests
black --check agent tools tests

echo "[lint] Formatting and lint checks passed"
