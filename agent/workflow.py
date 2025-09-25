"""Workflow orchestrating the HKNews agent."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from textwrap import fill
from typing import Iterable, List, Optional

from .config import AppSettings
from .models import ArticleContent, StoryDigest, StoryMetadata
from tools import (
    AIReportGenerator,
    ContentFilterError,
    DeepSeekSummarizer,
    FetchContent,
    FetchContentError,
    FetchHackerNews,
    FetchHackerNewsError,
    GeneratedReport,
    HackerNewsItem,
    ReportGenerationError,
    SummaryError,
    TechContentFilter,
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
        report_generator: AIReportGenerator | None = None,
        content_filter: TechContentFilter | None = None,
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

        report_settings = settings.report
        if (
            report_settings.ai_generated
            and credentials.deepseek_api_key
            and credentials.deepseek_base_url
        ):
            self._report_generator = report_generator or AIReportGenerator(
                api_key=credentials.deepseek_api_key,
                base_url=credentials.deepseek_base_url,
                model=report_settings.model,
                max_tokens=report_settings.max_tokens,
                temperature=report_settings.temperature,
                timeout=network.request_timeout,
                user_agent=network.user_agent,
            )
        else:
            self._report_generator = None

        # Initialize content filter
        filter_settings = settings.content_filter
        if (
            filter_settings.enabled
            and credentials.deepseek_api_key
            and credentials.deepseek_base_url
        ):
            self._content_filter = content_filter or TechContentFilter(
                api_key=credentials.deepseek_api_key,
                base_url=credentials.deepseek_base_url,
                model=filter_settings.model,
                temperature=filter_settings.temperature,
                timeout=network.request_timeout,
                user_agent=network.user_agent,
                min_confidence_threshold=filter_settings.min_confidence_threshold,
            )
        else:
            self._content_filter = None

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
        filtered_count = 0

        for item in items:
            digest = self._build_digest(item)

            # Apply content filtering if enabled
            if self._content_filter is not None:
                if not self._is_tech_worthy(digest):
                    filtered_count += 1
                    LOGGER.debug(
                        "Story filtered out (not tech-worthy): %s",
                        digest.metadata.title[:50] + "..." if len(digest.metadata.title) > 50 else digest.metadata.title
                    )
                    continue

            digests.append(digest)

        LOGGER.debug(
            "Collected %s stories for report (filtered out %s non-tech stories)",
            len(digests),
            filtered_count
        )
        return digests

    def _write_report(self, output_dir: Path, digests: Iterable[StoryDigest]) -> Path:
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d-%H%M")
        report_path = output_dir / f"{timestamp}-hn-digest.md"
        digests_list = list(digests)

        # Try AI-generated report first
        if self._report_generator is not None:
            try:
                generated_report = self._report_generator.generate_report(
                    digests_list,
                    self.settings.agent.min_score,
                    self._summariser is not None,
                )
                report_content = self._format_ai_report(generated_report, digests_list)
                report_path.write_text(report_content, encoding="utf-8")
                LOGGER.info("Generated AI-powered report")
                return report_path
            except ReportGenerationError as exc:  # pragma: no cover - network failures
                LOGGER.warning("AI report generation failed, falling back to traditional format: %s", exc)

        # Fallback to traditional report format
        report_content = self._format_traditional_report(digests_list)
        report_path.write_text(report_content, encoding="utf-8")
        LOGGER.info("Generated traditional report")
        return report_path

    def _format_ai_report(self, generated_report: GeneratedReport, digests_list: List[StoryDigest]) -> str:
        """Format AI-generated report with metadata."""
        lines = [
            f"# {generated_report.title}",
            "",
            f"Generated: {datetime.now(timezone.utc).isoformat()}",
            "Report Type: AI-Generated",
            f"Stories analyzed: {len(digests_list)}",
            "",
            generated_report.content,
        ]
        return "\n".join(lines)

    def _format_traditional_report(self, digests_list: List[StoryDigest]) -> str:
        """Format traditional report structure."""
        lines = ["# HKNews Digest", "", f"Generated: {datetime.now(timezone.utc).isoformat()}", ""]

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

        return "\n".join(lines)

    def _is_tech_worthy(self, digest: StoryDigest) -> bool:
        """Determine if a story digest is tech-worthy using AI content filter."""
        if self._content_filter is None:
            return True  # No filtering if content filter is disabled

        try:
            # Get content preview for better analysis
            content_preview = None
            if digest.content and digest.content.text:
                content_preview = digest.content.text.strip()[:500]  # First 500 chars

            analysis = self._content_filter.is_tech_worthy(
                digest.metadata,
                content_preview
            )

            should_include = self._content_filter.should_include_in_journal(analysis)

            if should_include:
                LOGGER.debug(
                    "Story passed tech filter - %s (confidence: %.2f, categories: %s)",
                    digest.metadata.title[:50] + "...",
                    analysis.confidence_score,
                    ", ".join(analysis.tech_categories[:3])  # Show first 3 categories
                )
            else:
                LOGGER.debug(
                    "Story failed tech filter - %s (confidence: %.2f, reason: %s)",
                    digest.metadata.title[:50] + "...",
                    analysis.confidence_score,
                    analysis.reason[:100] + "..." if len(analysis.reason) > 100 else analysis.reason
                )

            return should_include

        except ContentFilterError as exc:  # pragma: no cover - network failures
            LOGGER.warning(
                "Content filtering failed for story '%s': %s. Including by default.",
                digest.metadata.title,
                exc
            )
            # If filtering fails, include the story by default (fail open)
            return True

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
