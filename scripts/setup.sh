#!/usr/bin/env bash
set -euo pipefail

VENV_DIR="${VENV_DIR:-.venv}"
PYTHON_BIN="${PYTHON_BIN:-python3}"

if [ ! -d "${VENV_DIR}" ]; then
  echo "[setup] Creating virtual environment at ${VENV_DIR}"
  "${PYTHON_BIN}" -m venv "${VENV_DIR}"
else
  echo "[setup] Virtual environment already exists at ${VENV_DIR}"
fi

# shellcheck disable=SC1090
source "${VENV_DIR}/bin/activate"

if [ -f requirements.txt ]; then
  echo "[setup] Installing requirements.txt"
  pip install -r requirements.txt
else
  echo "[setup] Skipping dependency install; requirements.txt missing"
fi

echo "[setup] Environment ready"
