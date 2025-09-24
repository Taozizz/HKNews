"""Workflow orchestrating the HKNews agent."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin, urlparse
from typing import Dict, Iterable, List, Optional, Sequence, Set

from .config import AppSettings
from bs4 import BeautifulSoup

from .models import (
    AgentPlan,
    ArticleContent,
    ContentMetadata,
    DecisionContext,
    DecisionRecord,
    DiscussionHighlight,
    MediaAsset,
    PlannedToolCall,
    ReferenceMaterial,
    StoryDigest,
    StoryDiscussion,
    StoryMetadata,
)
from .prompts import TOOL_CATALOGUE, build_prompt_bundle
from .reporting import MarkdownReportWriter
from .controller import AgentController
from tools import (
    FetchComments,
    FetchCommentsError,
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
    """Agent-oriented workflow that orchestrates tools and report rendering."""

    def __init__(
        self,
        settings: AppSettings,
        *,
        hn_fetcher: FetchHackerNews | None = None,
        content_fetcher: FetchContent | None = None,
        comments_fetcher: FetchComments | None = None,
        summariser: DeepSeekSummarizer | None = None,
        report_writer: MarkdownReportWriter | None = None,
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

        if settings.agent.enable_comments:
            self._comments_fetcher = comments_fetcher or FetchComments(
                timeout=network.request_timeout,
                max_retries=network.max_retries,
                user_agent=network.user_agent,
            )
        else:
            self._comments_fetcher = None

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

        self._report_writer = report_writer or MarkdownReportWriter()
        self._tool_usage: list[str] = []
        default_tools: set[str] = set()
        if self._content_fetcher is not None:
            default_tools.add("fetch_content")
        if self._comments_fetcher is not None:
            default_tools.add("fetch_comments")
        if self._summariser is not None:
            default_tools.add("summarise_article")
            if self._comments_fetcher is not None:
                default_tools.add("summarise_comments")
        self._default_story_tools = frozenset(default_tools)
        self._planner = AgentController(
            settings,
            content_enabled=self._content_fetcher is not None,
            comments_enabled=self._comments_fetcher is not None,
            summary_enabled=self._summariser is not None,
        )

    def run(self, output_dir: Path, dry_run: bool = False) -> Path | None:
        output_dir.mkdir(parents=True, exist_ok=True)
        LOGGER.debug(
            "Workflow run started (output_dir=%s, dry_run=%s)", output_dir, dry_run
        )

        self._tool_usage.clear()
        decision_context = self._build_decision_context()
        planned_tools = self._build_planned_tools()

        if dry_run:
            preview_path = self._write_dry_run_preview(output_dir, decision_context, planned_tools)
            LOGGER.info("Dry run plan written to %s", preview_path)
            return None

        candidates = self._fetch_candidate_items()
        plan = self._planner.plan(decision_context, candidates)
        selected_items, story_tool_map, global_tool_sequence = self._prepare_execution_targets(
            plan, candidates
        )
        candidate_lookup = {item.id: item for item in candidates}
        if plan.notes:
            LOGGER.info("Planner notes: %s", plan.notes)
        LOGGER.debug(
            "Planner selected ids: %s; tool sequence: %s",
            plan.selected_story_ids,
            [step.tool for step in plan.tool_steps],
        )

        prompt_bundle = build_prompt_bundle(decision_context, candidates)
        LOGGER.debug(
            "Prepared agent prompts: system=%s chars, user=%s chars",
            len(prompt_bundle.system),
            len(prompt_bundle.user),
        )

        digests = self._build_story_digests(selected_items, story_tool_map)
        timestamp = datetime.utcnow()
        self._register_global_tools(global_tool_sequence)
        report_path = self._report_writer.write(
            output_dir,
            decision_context,
            digests,
            tool_usage=self._tool_usage,
            timestamp=timestamp,
        )
        self._write_decision_log(
            output_dir,
            decision_context,
            digests,
            timestamp,
            omitted=plan.omitted_story_reasons,
            candidates=candidate_lookup,
        )
        LOGGER.info("Report written to %s", report_path)
        return report_path

    def _fetch_candidate_items(self) -> List[HackerNewsItem]:
        try:
            self._tool_usage.append("fetch_hacker_news")
            items = self._hn_fetcher.fetch_top_stories(
                limit=self.settings.agent.max_items,
                min_score=self.settings.agent.min_score,
            )
        except FetchHackerNewsError as exc:  # pragma: no cover - network failures
            LOGGER.error("Failed to fetch Hacker News stories: %s", exc)
            return []
        return items

    def _build_story_digests(
        self,
        items: Iterable[HackerNewsItem],
        story_tool_map: Dict[int, Set[str]],
    ) -> List[StoryDigest]:
        digests: List[StoryDigest] = []
        for item in items:
            enabled_tools = story_tool_map.get(item.id)
            digest = self._build_digest(item, enabled_tools)
            digests.append(digest)
        LOGGER.debug("Collected %s stories for report", len(digests))
        return digests

    def _register_global_tools(self, sequence: Sequence[str]) -> None:
        valid = {"compose_markdown", "validate_markdown"}
        ordered: List[str] = []
        seen: Set[str] = set()
        for tool in sequence:
            if tool in valid and tool not in seen:
                ordered.append(tool)
                seen.add(tool)
        if not ordered:
            ordered = ["compose_markdown", "validate_markdown"]
        for tool in ordered:
            self._tool_usage.append(tool)

    def _build_digest(
        self,
        item: HackerNewsItem,
        enabled_tools: Optional[Set[str]] = None,
    ) -> StoryDigest:
        discussion_url = item.discussion_url
        article_url = item.url or discussion_url

        content: Optional[ArticleContent] = None
        discussion: Optional[StoryDiscussion] = None
        tool_flags = set(enabled_tools) if enabled_tools is not None else set(self._default_story_tools)

        if (
            "fetch_content" in tool_flags
            and self.settings.output.include_raw_html
            and self._content_fetcher is not None
        ):
            try:
                self._tool_usage.append("fetch_content")
                retrieved = self._content_fetcher.fetch(article_url)
                metadata = None
                if retrieved.metadata is not None:
                    fetched = retrieved.metadata
                    metadata = ContentMetadata(
                        title=fetched.title,
                        description=fetched.description,
                        author=fetched.author,
                        published_at=fetched.published_at,
                        site_name=fetched.site_name,
                        word_count=fetched.word_count,
                        reading_time_minutes=fetched.reading_time_minutes,
                    )
                media_assets: List[MediaAsset] = []
                for asset in getattr(retrieved, "media", []) or []:
                    media_assets.append(
                        MediaAsset(
                            kind=asset.kind,
                            source=asset.source,
                            caption=asset.caption,
                            language=asset.language,
                            text=asset.text,
                        )
                    )
                content = ArticleContent(
                    source_url=retrieved.url,
                    text=retrieved.text,
                    html=retrieved.html,
                    summary=self._sanitize_text(retrieved.summary),
                    metadata=metadata,
                    media=media_assets,
                )
                self._populate_references(content, retrieved.html, article_url)
            except FetchContentError as exc:  # pragma: no cover - network failures
                LOGGER.warning("Unable to fetch article content (%s): %s", article_url, exc)

        if (
            "fetch_comments" in tool_flags
            and self.settings.agent.enable_comments
            and self._comments_fetcher is not None
        ):
            try:
                self._tool_usage.append("fetch_comments")
                thread = self._comments_fetcher.fetch_thread(
                    item.id,
                    limit=self.settings.comments.max_threads,
                    max_depth=self.settings.comments.max_depth,
                    min_score=self.settings.comments.min_score,
                )
            except FetchCommentsError as exc:  # pragma: no cover - network failures
                LOGGER.warning("Unable to fetch comments for %s: %s", item.id, exc)
            else:
                highlights: List[DiscussionHighlight] = []
                for highlight in thread.highlights:
                    highlights.append(
                        DiscussionHighlight(
                            comment_id=highlight.id,
                            author=highlight.author,
                            score=highlight.score,
                            depth=highlight.depth,
                            url=highlight.url,
                            text=highlight.text,
                            created_at=highlight.created_at,
                            reply_count=getattr(highlight, "reply_count", 0),
                        )
                    )
                if (
                    "summarise_comments" in tool_flags
                    and highlights
                    and self._summariser is not None
                ):
                    try:
                        self._tool_usage.append("summarise_comments")
                        labelled = self._summariser.summarise_comment_highlights(
                            story_title=item.title,
                            highlights=highlights,
                        )
                    except SummaryError as exc:  # pragma: no cover - network failures
                        LOGGER.warning(
                            "Failed to label discussion highlights for %s (%s): %s",
                            item.id,
                            item.title,
                            exc,
                        )
                    else:
                        by_id = {entry.comment_id: entry for entry in labelled}
                        for highlight in highlights:
                            matched = by_id.get(highlight.comment_id)
                            if matched:
                                highlight.summary = matched.summary
                                highlight.tags = matched.tags
                discussion = StoryDiscussion(
                    total_comments=thread.total_count,
                    harvested=thread.harvested_count,
                    heat_score=thread.heat_score,
                    highlights=highlights,
                )

        metadata = StoryMetadata(
            id=item.id,
            title=item.title,
            url=article_url,
            score=item.score,
            author=item.author,
            comment_count=item.comment_count,
            discussion_url=discussion_url if self.settings.agent.enable_comments else "",
            rank=item.rank,
            submitted_at=item.submitted_at,
            age_minutes=item.age_minutes,
        )

        digest = StoryDigest(
            metadata=metadata,
            content=content,
            discussion=discussion,
        )

        if "summarise_article" in tool_flags and self._summariser is not None:
            try:
                self._tool_usage.append("summarise_article")
                result = self._summariser.summarise(metadata, content, discussion)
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

    def _build_decision_context(self) -> DecisionContext:
        history, covered_ids = self._load_history(self.settings.agent.history_window)
        goal = "Generate today's Hacker News digest highlighting the highest-signal stories."
        context = DecisionContext(
            goal=goal,
            run_at=datetime.utcnow(),
            length_budget_words=self.settings.agent.length_budget_words,
            history=history,
            already_covered_ids=covered_ids,
            tool_catalogue=list(TOOL_CATALOGUE.keys()),
            media_budget=(
                self.settings.output.max_media_items
                if self.settings.output.include_raw_html
                else 0
            ),
            structure_validation=self.settings.output.enforce_structure,
        )
        return context

    def _load_history(self, window: int) -> tuple[List[str], List[int]]:
        reports_dir = self.settings.output.reports_dir
        if not reports_dir.exists():
            return [], []

        report_files = sorted(
            reports_dir.glob("*-hn-digest.md"),
            key=lambda path: path.name,
            reverse=True,
        )
        names: List[str] = []
        covered: List[int] = []
        for path in report_files[:window]:
            names.append(path.name)
            covered.extend(self._extract_story_ids(path))
        return names, covered

    @staticmethod
    def _extract_story_ids(path: Path) -> List[int]:
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        for line in lines[:20]:
            if line.startswith("story_ids:"):
                _, payload = line.split(":", 1)
                payload = payload.strip()
                try:
                    data = json.loads(payload)
                except json.JSONDecodeError:
                    return []
                if isinstance(data, list):
                    return [int(item) for item in data if isinstance(item, int)]
                return []
        return []

    def _build_planned_tools(self) -> List[PlannedToolCall]:
        planned: List[PlannedToolCall] = [
            PlannedToolCall(
                name="fetch_hacker_news",
                description="Collect top Hacker News stories with scoring metadata.",
                inputs={
                    "limit": self.settings.agent.max_items,
                    "min_score": self.settings.agent.min_score,
                },
            ),
        ]
        planned.append(
            PlannedToolCall(
                name="fetch_content",
                description="Retrieve article bodies and metadata for shortlisted stories.",
                inputs={"stories": "selected_by_agent"},
            )
        )
        if self.settings.agent.enable_comments:
            planned.append(
                PlannedToolCall(
                    name="fetch_comments",
                    description="Sample Hacker News comments to gauge discussion heat and highlights.",
                    inputs={
                        "max_threads": self.settings.comments.max_threads,
                        "max_depth": self.settings.comments.max_depth,
                    },
                )
            )
        if self._summariser is not None:
            planned.append(
                PlannedToolCall(
                    name="summarise_article",
                    description="Transform story content into concise summaries and insights.",
                    inputs={"stories": "selected_by_agent"},
                )
            )
            if self.settings.agent.enable_comments:
                planned.append(
                    PlannedToolCall(
                        name="summarise_comments",
                        description="Label standout discussion highlights with short takeaways and tags.",
                        inputs={"stories": "selected_by_agent"},
                    )
                )
        planned.append(
            PlannedToolCall(
                name="compose_markdown",
                description="Arrange selected stories into the final Markdown digest respecting constraints.",
                inputs={
                    "reports_dir": str(self.settings.output.reports_dir),
                    "filename_template": "{timestamp}-hn-digest.md",
                },
            )
        )
        planned.append(
            PlannedToolCall(
                name="validate_markdown",
                description="Check heading structure and readability; rollback to plain digest if invalid.",
                inputs={"enforce_structure": self.settings.output.enforce_structure},
            )
        )
        return planned

    def _prepare_execution_targets(
        self,
        plan: AgentPlan,
        candidates: Sequence[HackerNewsItem],
    ) -> tuple[List[HackerNewsItem], Dict[int, Set[str]], List[str]]:
        candidate_by_id = {item.id: item for item in candidates}
        selected_items: List[HackerNewsItem] = []
        seen: Set[int] = set()
        for story_id in plan.selected_story_ids:
            item = candidate_by_id.get(story_id)
            if item is None or story_id in seen:
                continue
            selected_items.append(item)
            seen.add(story_id)

        if not selected_items:
            selected_items = list(candidates[: self.settings.agent.max_items])

        story_ids = [item.id for item in selected_items]
        story_tool_map: Dict[int, Set[str]] = {}
        per_story_tools = {
            "fetch_content",
            "fetch_comments",
            "summarise_article",
            "summarise_comments",
        }
        for step in plan.tool_steps:
            if step.tool not in per_story_tools:
                continue
            raw_ids = None
            if isinstance(step.arguments, dict):
                raw_ids = step.arguments.get("story_ids")
            resolved_ids = self._normalise_story_ids(raw_ids, story_ids)
            for story_id in resolved_ids:
                if story_id not in story_ids:
                    continue
                story_tool_map.setdefault(story_id, set()).add(step.tool)

        global_sequence = [
            step.tool
            for step in plan.tool_steps
            if step.tool in {"compose_markdown", "validate_markdown"}
        ]
        return selected_items, story_tool_map, global_sequence

    @staticmethod
    def _normalise_story_ids(raw_ids: object, fallback_ids: Sequence[int]) -> List[int]:
        if isinstance(raw_ids, list):
            resolved: List[int] = []
            seen: Set[int] = set()
            for value in raw_ids:
                try:
                    story_id = int(value)
                except (TypeError, ValueError):
                    continue
                if story_id in seen:
                    continue
                resolved.append(story_id)
                seen.add(story_id)
            if resolved:
                return resolved
        return list(fallback_ids)

    def _write_dry_run_preview(
        self,
        output_dir: Path,
        context: DecisionContext,
        planned_tools: Iterable[PlannedToolCall],
    ) -> Path:
        timestamp = datetime.utcnow()
        preview_payload = {
            "context": {
                "goal": context.goal,
                "run_at": context.run_at.isoformat(),
                "length_budget_words": context.length_budget_words,
                "history": context.history,
                "already_covered_ids": context.already_covered_ids,
                "tool_catalogue": context.tool_catalogue,
                "media_budget": context.media_budget,
                "structure_validation": context.structure_validation,
            },
            "planned_tools": [asdict(tool) for tool in planned_tools],
            "output_constraints": {
                "reports_dir": str(output_dir),
                "filename_template": self._report_writer._constraints.filename_template,
                "header_title": self._report_writer._constraints.header_title,
                "max_media_items": self.settings.output.max_media_items,
            },
        }
        prompt_bundle = build_prompt_bundle(context, [])
        preview_payload["prompt"] = {
            "system": prompt_bundle.system,
            "user": prompt_bundle.user,
            "tools": prompt_bundle.tools,
        }

        timestamp_slug = timestamp.strftime("%Y-%m-%d-%H%M")
        preview_path = output_dir / f"{timestamp_slug}-dry-run-preview.json"
        preview_path.write_text(
            json.dumps(preview_payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return preview_path

    def _write_decision_log(
        self,
        output_dir: Path,
        context: DecisionContext,
        digests: Iterable[StoryDigest],
        timestamp: datetime,
        *,
        omitted: Dict[int, str] | None = None,
        candidates: Dict[int, HackerNewsItem] | None = None,
    ) -> None:
        entries: List[DecisionRecord] = []
        for digest in digests:
            reference_count = len(digest.content.references) if digest.content else 0
            entries.append(
                DecisionRecord(
                    story_id=digest.metadata.id,
                    title=digest.metadata.title,
                    included=True,
                    reason="selected",
                    score=digest.metadata.score,
                    timestamp=timestamp,
                    references=reference_count,
                )
            )

        if omitted:
            for story_id, reason in omitted.items():
                item = candidates.get(story_id) if candidates else None
                title = item.title if item else f"Story {story_id}"
                score = item.score if item else 0
                entries.append(
                    DecisionRecord(
                        story_id=story_id,
                        title=title,
                        included=False,
                        reason=reason,
                        score=score,
                        timestamp=timestamp,
                        references=0,
                    )
                )

        if not entries:
            return

        log_path = output_dir / "decision-log.jsonl"
        with log_path.open("a", encoding="utf-8") as handle:
            for entry in entries:
                handle.write(
                    json.dumps(
                        {
                            "story_id": entry.story_id,
                            "title": entry.title,
                            "included": entry.included,
                            "reason": entry.reason,
                            "score": entry.score,
                            "timestamp": entry.timestamp.isoformat(),
                            "references": entry.references,
                        }
                    )
                    + "\n"
                )

    def _populate_references(
        self,
        content: ArticleContent,
        html: str,
        base_url: str,
    ) -> None:
        external_conf = self.settings.output.external
        if not external_conf.enabled:
            return
        if not html or not self._content_fetcher:
            return

        soup = BeautifulSoup(html, "html.parser")
        candidates: List[str] = []
        seen: set[str] = set()
        base_host = urlparse(base_url).netloc

        for anchor in soup.find_all("a", href=True):
            href = anchor.get("href") or ""
            href = href.strip()
            if not href or href.startswith("#"):
                continue
            absolute = urljoin(base_url, href)
            parsed = urlparse(absolute)
            if not parsed.scheme.startswith("http"):
                continue
            if parsed.netloc in {"news.ycombinator.com", base_host}:
                continue
            if absolute in seen:
                continue
            seen.add(absolute)
            candidates.append(absolute)
            if len(candidates) >= external_conf.max_links * 2:
                break

        references: List[ReferenceMaterial] = []
        for link in candidates:
            if len(references) >= external_conf.max_links:
                break
            try:
                self._tool_usage.append("fetch_reference")
                fetched = self._content_fetcher.fetch(link)
            except FetchContentError:
                continue
            metadata = fetched.metadata
            references.append(
                ReferenceMaterial(
                    url=fetched.url,
                    title=self._sanitize_text(metadata.title) if metadata else None,
                    summary=self._sanitize_text(fetched.summary),
                    site_name=metadata.site_name if metadata else None,
                    word_count=metadata.word_count if metadata else None,
                    reading_time_minutes=metadata.reading_time_minutes if metadata else None,
                )
            )

        content.references = references

    @staticmethod
    def _sanitize_text(value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        if not isinstance(value, str):
            value = str(value)
        if not value.strip():
            return None
        cleaned_chars: list[str] = []
        for char in value:
            if (char.isprintable() and char not in {"\x0b", "\x0c"}) or char in "\n\r\t ":
                cleaned_chars.append(char)
            else:
                cleaned_chars.append(" ")
        cleaned = "".join(cleaned_chars)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        return cleaned or None
