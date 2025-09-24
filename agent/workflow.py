"""Workflow scaffold for orchestrating the HKNews agent."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable, List

from .config import AppSettings

LOGGER = logging.getLogger("hknews.workflow")


@dataclass
class Story:
    """Represents a Hacker News story summary."""

    title: str
    url: str
    score: int
    author: str


class Workflow:
    """Minimal workflow to demonstrate report generation."""

    def __init__(self, settings: AppSettings):
        self.settings = settings

    def run(self, output_dir: Path, dry_run: bool = False) -> Path | None:
        output_dir.mkdir(parents=True, exist_ok=True)
        LOGGER.debug(
            "Workflow run started (output_dir=%s, dry_run=%s)", output_dir, dry_run
        )

        if dry_run:
            LOGGER.info(
                "Dry run: would fetch up to %s stories with min_score %s.",
                self.settings.agent.max_items,
                self.settings.agent.min_score,
            )
            return None

        stories = self._collect_stories()
        report_path = self._write_report(output_dir, stories)
        LOGGER.info("Report written to %s", report_path)
        return report_path

    def _collect_stories(self) -> List[Story]:
        LOGGER.warning(
            "Collect stories is currently mocked; integrate FetchHackerNews when ready."
        )
        sample_titles = (
            "DeepSeek Agent Architecture Patterns",
            "Efficient HTML Parsing with Selectolax",
            "Observability Playbook for Autonomous Agents",
        )
        return [
            Story(
                title=title,
                url="https://news.ycombinator.com/",
                score=self.settings.agent.min_score + index * 10,
                author="hknews-bot",
            )
            for index, title in enumerate(sample_titles[: self.settings.agent.max_items])
        ]

    def _write_report(self, output_dir: Path, stories: Iterable[Story]) -> Path:
        timestamp = datetime.utcnow().strftime("%Y-%m-%d-%H%M")
        report_path = output_dir / f"{timestamp}-hn-digest.md"

        lines = ["# HKNews Digest", "", f"Generated: {datetime.utcnow().isoformat()}Z", ""]
        for idx, story in enumerate(stories, start=1):
            lines.append(f"## Story {idx}: {story.title}")
            lines.append(f"- Link: {story.url}")
            lines.append(f"- Score: {story.score}")
            lines.append(f"- Author: {story.author}")
            lines.append("")

        if not stories:
            lines.append("No stories matched the current filters.")

        if self.settings.output.include_raw_html:
            lines.append("_Raw content capture enabled but not implemented in scaffold._")

        report_path.write_text("\n".join(lines), encoding="utf-8")
        return report_path
