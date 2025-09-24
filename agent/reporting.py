"""Utilities that transform digests into Markdown reports."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable, Sequence

from .models import DecisionContext, StoryDigest


@dataclass(frozen=True)
class ReportConstraints:
    """Soft constraints communicated to the agent and renderer."""

    filename_template: str = "{timestamp}-hn-digest.md"
    header_title: str = "HKNews Daily Digest"


class MarkdownComposer:
    """Interface responsible for producing Markdown body content."""

    def compose(self, context: DecisionContext, digests: Sequence[StoryDigest]) -> str:
        raise NotImplementedError


class DefaultMarkdownComposer(MarkdownComposer):
    """Heuristic composer that mirrors the agent's expected behaviour."""

    def compose(self, context: DecisionContext, digests: Sequence[StoryDigest]) -> str:
        run_date = context.run_at.date().isoformat()
        lines: list[str] = [f"# HKNews Daily Digest — {run_date}", ""]

        if not digests:
            lines.append(
                "No qualifying stories were selected today. Investigate the filters or Hacker News availability."
            )
            return "\n".join(lines)

        sorted_digests = sorted(digests, key=lambda item: item.metadata.score, reverse=True)

        lines.append("## Highlights")
        lines.append(
            "Top discussions ranked by score after applying the agent's selection strategy."
        )
        lines.append("")

        for digest in sorted_digests:
            meta = digest.metadata
            lines.append(f"### {meta.title}")
            lines.append(
                f"Score {meta.score} · Comments {meta.comment_count} · Rank {meta.rank} · Age {meta.age_minutes}m"
            )
            lines.append(f"Source: {meta.url}")
            if meta.discussion_url:
                lines.append(f"HN Discussion: {meta.discussion_url}")

            if digest.summary:
                lines.append("")
                lines.append(digest.summary.strip())

            if digest.insights:
                lines.append("")
                lines.append("Key insights:")
                for insight in digest.insights:
                    lines.append(f"- {insight}")

            content = digest.content
            if content and content.metadata:
                details: list[str] = []
                meta_section = content.metadata
                if meta_section.author:
                    details.append(f"Author: {meta_section.author}")
                if meta_section.published_at:
                    details.append(
                        f"Published: {meta_section.published_at.isoformat()}"
                    )
                if meta_section.word_count:
                    details.append(f"Approx. words: {meta_section.word_count}")
                if meta_section.site_name:
                    details.append(f"Source: {meta_section.site_name}")
                if details:
                    lines.append("")
                    lines.append("Content metadata: " + "; ".join(details))

            if content and content.summary:
                lines.append("")
                lines.append("Article snapshot:")
                lines.append(content.summary.strip())

            lines.append("")

        lines.append(
            "---\nGenerated autonomously; adjust agent prompts or filters to evolve the briefing."
        )
        return "\n".join(lines).strip() + "\n"


class MarkdownReportWriter:
    """High-level helper that applies constraints and writes the final report."""

    def __init__(
        self,
        *,
        composer: MarkdownComposer | None = None,
        constraints: ReportConstraints | None = None,
    ) -> None:
        self._composer = composer or DefaultMarkdownComposer()
        self._constraints = constraints or ReportConstraints()

    def write(
        self,
        output_dir: Path,
        context: DecisionContext,
        digests: Iterable[StoryDigest],
        *,
        tool_usage: Iterable[str],
        timestamp: datetime,
    ) -> Path:
        """Serialize the composed Markdown plus minimal metadata to disk."""

        output_dir.mkdir(parents=True, exist_ok=True)
        digest_list = list(digests)
        body = self._composer.compose(context, digest_list)

        front_matter = {
            "title": self._constraints.header_title,
            "generated_at": timestamp.isoformat(),
            "word_budget": context.length_budget_words,
            "tools_used": list(tool_usage),
            "story_ids": [digest.metadata.id for digest in digest_list],
        }

        lines = ["---"]
        for key, value in front_matter.items():
            lines.append(f"{key}: {json.dumps(value)}")
        lines.append("---")
        lines.append("")
        lines.append(body.rstrip())
        lines.append("")

        timestamp_slug = timestamp.strftime("%Y-%m-%d-%H%M")
        filename = self._constraints.filename_template.format(timestamp=timestamp_slug)
        path = output_dir / filename
        path.write_text("\n".join(lines), encoding="utf-8")
        return path
