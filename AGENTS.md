# Repository Guidelines

## Project Structure & Module Organization
Target structure keeps the autonomous agent predictable: `agent/` hosts orchestration flows and prompt assets, `tools/` encapsulates Hacker News fetchers, content parsers, and summarizers, `reports/` stores generated Markdown digests, `configs/` holds versioned templates such as `settings.example.yaml`, `scripts/` exposes runnable entry points, `tests/` contains unit and integration suites, and `docs/` preserves design briefs (for example `docs/agent-dev-doc.md`). Seed new folders with `.gitkeep`, mirror runtime-only artefacts under `.gitignore`, and name reports `reports/YYYY-MM-DD-hn-digest.md` for easy diffing.

## Build, Test, and Development Commands
Use Python 3.11 and a local virtual environment. Typical workflow:
- `python -m venv .venv && source .venv/bin/activate` creates an isolated interpreter.
- `pip install -r requirements.txt` (or `poetry install` if the team switches to Poetry) syncs dependencies; update the lockfile when libraries change.
- `make run` should execute the end-to-end Hacker News sweep; until the Makefile lands, run `python -m agent.cli run` for the same effect.
- `make lint` bundles style checks, and `make test` gates CI.

## Coding Style & Naming Conventions
Format Python with `black` (line length 100) and lint with `ruff`; both must pass before merging. Modules and directories use `snake_case`, classes use `PascalCase`, and configuration keys stay lower-case with hyphen separators in YAML. Prefer descriptive tool names like `fetch_hacker_news.py`, annotate public functions, and add docstrings for cross-module utilities.

## Testing Guidelines
House all tests in `tests/` mirroring the source tree (`tests/tools/test_fetch_content.py`, etc.). Use `pytest` with short, behavior-focused test names and fixtures that record HN API responses. Run `pytest --maxfail=1 -q` locally; aim for >=80% coverage on tools touching external services and add regression tests for every bug fix.

## Commit & Pull Request Guidelines
History currently uses short imperative subjects (`project init`); continue that style and keep summaries under 72 characters. Optionally prefix with the touched area (`tools:`, `agent:`) when scope is clear. Each PR should describe the workflow impact, link any planning issues, note config changes, and attach sample report diffs or logs when the output changes. Request review once CI (lint + tests) is green.

## Configuration & Security Practices
Check in template configs only; place real credentials in `.env` or `configs/settings.local.yaml` excluded via `.gitignore`. Mask API keys in logs, throttle external calls with retry/backoff, and document any new environment variable in both the template file and PR description.
