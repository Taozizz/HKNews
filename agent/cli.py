"""Command line interface for the HKNews autonomous agent."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Iterable

from .config import AppSettings, load_settings
from .workflow import Workflow
from .decisions import read_decision_log

LOGGER = logging.getLogger("hknews.agent")


def configure_logging(verbose: bool) -> None:
    """Initialise logging with an optional verbose mode."""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        # level=level,
        level = logging.DEBUG,
        format="[%(levelname)s] %(asctime)s %(name)s: %(message)s",
    )


def run_agent(output_dir: Path | None, dry_run: bool, config_path: Path | None) -> int:
    """Execute the agent workflow using the provided settings."""
    settings: AppSettings = load_settings(config_path)
    LOGGER.debug("Loaded settings: %s", settings.model_dump())

    target_dir = output_dir or settings.output.reports_dir
    workflow = Workflow(settings)
    workflow.run(target_dir, dry_run=dry_run)
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Create the top-level argument parser."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verbose", action="store_true", help="Enable debug logging")

    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Execute the HKNews workflow")
    run_parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Path to a YAML settings file (defaults to configs/settings.local.yaml)",
    )
    run_parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Directory where generated reports are stored",
    )
    run_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Skip network traffic and simply validate configuration",
    )
    run_parser.set_defaults(handler=_handle_run)

    log_parser = subparsers.add_parser("decisions", help="Inspect decision logs")
    log_parser.add_argument(
        "logpath",
        type=Path,
        nargs="?",
        default=Path("reports/decision-log.jsonl"),
        help="Path to a decision log file (defaults to reports/decision-log.jsonl)",
    )
    log_parser.add_argument(
        "--limit",
        type=int,
        default=10,
        help="Maximum number of entries to display",
    )
    log_parser.set_defaults(handler=_handle_decisions)

    return parser


def _handle_run(args: argparse.Namespace) -> int:
    return run_agent(args.output, args.dry_run, args.config)


def _handle_decisions(args: argparse.Namespace) -> int:
    entries = read_decision_log(args.logpath)
    if not entries:
        print("No decisions recorded.")
        return 0

    for entry in sorted(entries, key=lambda item: item.timestamp, reverse=True)[: args.limit]:
        print(
            f"[{entry.timestamp.isoformat()}] #{entry.story_id} {entry.title}"
            f" | score={entry.score} heat={entry.comment_heat} refs={entry.references}"
        )
        print(f"  included={entry.included} reason={entry.reason}")

    return 0


def main(argv: Iterable[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    configure_logging(args.verbose)

    handler = getattr(args, "handler", None)
    if handler is None:
        parser.print_help()
        return 1
    return handler(args)


if __name__ == "__main__":
    sys.exit(main())
