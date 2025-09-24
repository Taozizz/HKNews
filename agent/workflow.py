"""Workflow orchestrating the HKNews agent."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from textwrap import fill
from typing import Iterable, List, Optional

from .config import AppSettings
from .models import ArticleContent, StoryDigest, StoryMetadata
from tools import (
    FetchContent,
    FetchContentError,
    FetchHackerNews,
    FetchHackerNewsError,
    HackerNewsItem,
    DeepSeekSummarizer,
    SummaryError,
)

LOGGER = logging.getLogger("hknews.workflow")

class Workflow:
    """Minimal workflow to demonstrate report generation."""

    def __init__(
        self,
        settings: AppSettings,
        *,
        hn_fetcher: FetchHackerNews | None = None,
        content_fetcher: FetchContent | None = None,
        summariser: DeepSeekSummarizer | None = None,
    ):
        self.settings = settings
        network = settings.network

        self._hn_fetcher = hn_fetcher or FetchHackerNews(
            timeout=network.request_timeout,
            max_retries=network.max_retries,
            user_agent=network.user_agent,
        )
        if content_fetcher is not None:
            self._content_fetcher = content_fetcher
        elif settings.output.include_raw_html:
            self._content_fetcher = FetchContent(
                timeout=network.request_timeout,
                max_retries=network.max_retries,
                user_agent=network.user_agent,
            )
        else:
            self._content_fetcher = None

        summary_settings = settings.summary
        credentials = settings.credentials
        if (
            summary_settings.enabled
            and credentials.deepseek_api_key
            and credentials.deepseek_base_url
        ):
            self._summariser = summariser or DeepSeekSummarizer(
                api_key=credentials.deepseek_api_key,
                base_url=credentials.deepseek_base_url,
                model=summary_settings.model,
                max_tokens=summary_settings.max_tokens,
                temperature=summary_settings.temperature,
                timeout=network.request_timeout,
                user_agent=network.user_agent,
                insight_count=summary_settings.insight_count,
            )
        else:
            self._summariser = None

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

        digests = self._collect_story_digests()
        report_path = self._write_report(output_dir, digests)
        LOGGER.info("Report written to %s", report_path)
        return report_path

    def _collect_story_digests(self) -> List[StoryDigest]:
        try:
            items = self._hn_fetcher.fetch_top_stories(
                limit=self.settings.agent.max_items,
                min_score=self.settings.agent.min_score,
            )
        except FetchHackerNewsError as exc:  # pragma: no cover - network failures
            LOGGER.error("Failed to fetch Hacker News stories: %s", exc)
            return []

        digests: List[StoryDigest] = []
        for item in items:
            digest = self._build_digest(item)
            digests.append(digest)
        LOGGER.debug("Collected %s stories for report", len(digests))
        return digests

    def _write_report(self, output_dir: Path, digests: Iterable[StoryDigest]) -> Path:
        timestamp = datetime.utcnow().strftime("%Y-%m-%d-%H%M")
        report_path = output_dir / f"{timestamp}-hn-digest.md"

        digests_list = list(digests)
        lines = ["# HKNews Digest", "", f"Generated: {datetime.utcnow().isoformat()}Z", ""]

        lines.append("## Overview")
        lines.append(f"- Stories processed: {len(digests_list)}")
        lines.append(f"- Min score threshold: {self.settings.agent.min_score}")
        lines.append(
            "- Summarisation: "
            + ("Enabled" if self._summariser is not None else "Disabled")
        )
        lines.append("")

        for idx, digest in enumerate(digests_list, start=1):
            meta = digest.metadata
            lines.append(f"## Story {idx}: {meta.title}")
            lines.append(f"- Link: {meta.url}")
            lines.append(f"- Score: {meta.score}")
            lines.append(f"- Author: {meta.author}")
            if meta.comment_count:
                if meta.discussion_url:
                    lines.append(
                        f"- Comments: {meta.comment_count} (Discussion: {meta.discussion_url})"
                    )
                else:
                    lines.append(f"- Comments: {meta.comment_count}")
            elif meta.discussion_url and self.settings.agent.enable_comments:
                lines.append(f"- Discussion: {meta.discussion_url}")
            lines.append("")

            if digest.summary:
                lines.append("### Summary")
                lines.append(digest.summary)
                lines.append("")

            if digest.insights:
                lines.append("### Insights")
                for insight in digest.insights:
                    lines.append(f"- {insight}")
                lines.append("")

            if (
                self.settings.output.include_raw_html
                and digest.content
                and digest.content.text
                and digest.content.text.strip()
            ):
                lines.append("### Content Preview")
                wrapped = fill(digest.content.text.strip(), width=100)
                lines.append("```text")
                lines.append(wrapped)
                lines.append("```")
                lines.append("")

        if not digests_list:
            lines.append("No stories matched the current filters.")

        report_path.write_text("\n".join(lines), encoding="utf-8")
        return report_path

    def _build_digest(self, item: HackerNewsItem) -> StoryDigest:
        discussion_url = f"https://news.ycombinator.com/item?id={item.id}"
        article_url = item.url or discussion_url

        content: Optional[ArticleContent] = None
        if self.settings.output.include_raw_html and self._content_fetcher is not None:
            try:
                retrieved = self._content_fetcher.fetch(article_url)
                content = ArticleContent(
                    source_url=retrieved.url,
                    text=retrieved.text,
                    html=retrieved.html,
                )
            except FetchContentError as exc:  # pragma: no cover - network failures
                LOGGER.warning("Unable to fetch article content (%s): %s", article_url, exc)

        metadata = StoryMetadata(
            id=item.id,
            title=item.title,
            url=article_url,
            score=item.score,
            author=item.author,
            comment_count=item.comment_count,
            discussion_url=discussion_url if self.settings.agent.enable_comments else "",
        )

        digest = StoryDigest(
            metadata=metadata,
            content=content,
        )

        if self._summariser is not None:
            try:
                result = self._summariser.summarise(metadata, content)
            except SummaryError as exc:  # pragma: no cover - network failures
                LOGGER.warning(
                    "Failed to summarise story %s (%s): %s",
                    metadata.id,
                    metadata.title,
                    exc,
                )
            else:
                digest.summary = result.summary
                digest.insights = result.insights

        return digest
