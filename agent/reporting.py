"""Utilities that transform digests into Markdown reports."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable, Sequence

from .models import DecisionContext, MediaAsset, StoryDigest

LOGGER = logging.getLogger("hknews.reporting")


@dataclass(frozen=True)
class ReportConstraints:
    """Soft constraints communicated to the agent and renderer."""

    filename_template: str = "{timestamp}-hn-digest.md"
    header_title: str = "HKNews Daily Digest"


class MarkdownComposer:
    """Interface responsible for producing Markdown body content."""

    def compose(self, context: DecisionContext, digests: Sequence[StoryDigest]) -> str:
        raise NotImplementedError

    def compose_fallback(self, context: DecisionContext, digests: Sequence[StoryDigest]) -> str:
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
                if meta_section.reading_time_minutes:
                    details.append(
                        f"Read time: {meta_section.reading_time_minutes} min"
                    )
                if details:
                    lines.append("")
                    lines.append("Content metadata: " + "; ".join(details))

            if content and content.summary:
                lines.append("")
                lines.append("Article snapshot:")
                lines.append(content.summary.strip())

            if content and content.media and context.media_budget > 0:
                lines.append("")
                lines.append("Media highlights:")
                for asset in content.media[: context.media_budget]:
                    lines.extend(self._format_media_asset(asset))

            if content and content.references:
                lines.append("")
                lines.append("Reference dives:")
                for reference in content.references:
                    title = reference.title or reference.url
                    lines.append(f"- {title} ({reference.url})")
                    if reference.summary:
                        lines.append(f"  {reference.summary}")
                    details: list[str] = []
                    if reference.site_name:
                        details.append(reference.site_name)
                    if reference.reading_time_minutes:
                        details.append(f"~{reference.reading_time_minutes} min read")
                    if details:
                        lines.append("  " + " | ".join(details))

            discussion = digest.discussion
            if discussion:
                lines.append("")
                lines.append("Discussion heat:")
                lines.append(
                    f"- Total comments: {discussion.total_comments} (sampled {discussion.harvested})"
                )
                lines.append(f"- Heat score: {discussion.heat_score}")
                if discussion.highlights:
                    lines.append("")
                    lines.append("Notable viewpoints:")
                    for highlight in discussion.highlights[:3]:
                        primary = highlight.summary or highlight.text
                        lines.append(
                            f"- ({highlight.score}★ {highlight.author}) {primary}"
                        )
                        if highlight.tags:
                            lines.append(
                                "  Tags: " + ", ".join(highlight.tags)
                            )
                        if highlight.summary and highlight.text:
                            lines.append(f"  Original: {highlight.text}")
                        if highlight.reply_count:
                            lines.append(
                                f"  Replies: {highlight.reply_count}"
                            )
                        lines.append(f"  Link: {highlight.url}")

            lines.append("")

        lines.append(
            "---\nGenerated autonomously; adjust agent prompts or filters to evolve the briefing."
        )
        return "\n".join(lines).strip() + "\n"

    def compose_fallback(self, context: DecisionContext, digests: Sequence[StoryDigest]) -> str:
        run_date = context.run_at.date().isoformat()
        lines: list[str] = [f"# HKNews Daily Digest — {run_date}", ""]

        if not digests:
            lines.append("No qualifying stories were selected today.")
            return "\n".join(lines).strip() + "\n"

        sorted_digests = sorted(digests, key=lambda item: item.metadata.score, reverse=True)
        for digest in sorted_digests:
            meta = digest.metadata
            lines.append(f"## {meta.title}")
            lines.append(
                f"Score {meta.score} · Comments {meta.comment_count} · Rank {meta.rank}"
            )
            lines.append(f"Link: {meta.url}")
            lines.append("")

        lines.append("Report structure rolled back due to validation issues.")
        return "\n".join(lines).strip() + "\n"

    @staticmethod
    def _format_media_asset(asset: MediaAsset) -> list[str]:
        if asset.kind == "image":
            caption = asset.caption or "Image"
            return [f"- Image: {caption} ({asset.source})"]
        if asset.kind == "code":
            language = asset.language or "text"
            snippet = asset.text or ""
            formatted = [f"- Code sample ({language}):", f"```{language}", snippet, "```"]
            return formatted
        caption = asset.caption or asset.text or asset.source
        return [f"- {asset.kind.title()}: {caption}"]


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
        validation = self._validate_markdown(body, context)

        if context.structure_validation and not validation["structure_ok"]:
            LOGGER.warning("Markdown validation failed; applying fallback composer.")
            body = self._composer.compose_fallback(context, digest_list)
            validation = self._validate_markdown(body, context)
            validation["rolled_back"] = True
        else:
            validation["rolled_back"] = False

        if not validation["within_budget"]:
            LOGGER.warning(
                "Markdown body exceeds word budget (words=%s, budget=%s).",
                validation["word_count"],
                context.length_budget_words,
            )

        media_used = sum(
            min(len(digest.content.media), context.media_budget)
            if digest.content and digest.content.media
            else 0
            for digest in digest_list
        )

        front_matter = {
            "title": self._constraints.header_title,
            "generated_at": timestamp.isoformat(),
            "word_budget": context.length_budget_words,
            "tools_used": list(tool_usage),
            "story_ids": [digest.metadata.id for digest in digest_list],
            "media_budget": context.media_budget,
            "media_used": media_used,
            "validation": validation,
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

    def _validate_markdown(self, body: str, context: DecisionContext) -> dict[str, object]:
        lines = body.splitlines()
        issues: list[str] = []
        structure_ok = True
        last_heading_level = 0

        if context.structure_validation:
            heading_found = False
            for line in lines:
                if not line.strip().startswith("#"):
                    continue
                heading_found = True
                hashes = len(line) - len(line.lstrip("#"))
                if hashes <= 0 or (len(line) > hashes and line[hashes] != " "):
                    structure_ok = False
                    issues.append(f"Malformed heading: '{line}'")
                    break
                if last_heading_level and hashes - last_heading_level > 1:
                    structure_ok = False
                    issues.append(
                        f"Heading level jumps from {last_heading_level} to {hashes}"
                    )
                    break
                last_heading_level = hashes
            if not heading_found:
                structure_ok = False
                issues.append("No headings detected in Markdown body.")

        word_count = len(body.split())
        within_budget = word_count <= context.length_budget_words
        if not within_budget:
            issues.append(
                "Word count exceeds configured budget"
            )

        return {
            "structure_ok": structure_ok or not context.structure_validation,
            "within_budget": within_budget,
            "word_count": word_count,
            "issues": issues,
        }
