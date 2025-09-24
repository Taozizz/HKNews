"""DeepSeek-powered summarisation utilities for HKNews."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import List, Optional, Sequence

from agent.models import (
    ArticleContent,
    DiscussionHighlight,
    StoryDiscussion,
    StoryMetadata,
)

LOGGER = logging.getLogger("hknews.tools.summary")

try:  # pragma: no cover - optional dependency
    from openai import OpenAI
except ImportError:  # pragma: no cover - optional dependency
    OpenAI = None  # type: ignore


class SummaryError(RuntimeError):
    """Raised when the summariser fails to produce output."""


@dataclass
class SummaryResult:
    """Structured summary data returned by the LLM."""

    summary: str
    insights: List[str]


@dataclass
class HighlightSummary:
    """Summarised viewpoint metadata for a Hacker News comment."""

    comment_id: int
    summary: str
    tags: List[str]


class DeepSeekSummarizer:
    """Client for generating concise summaries via DeepSeek's OpenAI compatible API."""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        model: str,
        max_tokens: int,
        temperature: float,
        timeout: float = 30.0,
        user_agent: str = "HKNews-Agent/0.1",
        insight_count: int = 3,
    ) -> None:
        if OpenAI is None:
            raise SummaryError("OpenAI SDK is required. Install it with 'pip install openai'.")
        if not api_key:
            raise SummaryError("DeepSeek API key is required for summarisation.")
        if not base_url:
            raise SummaryError("DeepSeek base URL must be configured.")
        if not base_url.startswith("http://") and not base_url.startswith("https://"):
            raise SummaryError("DeepSeek base URL must include http:// or https://.")

        clean_base = base_url.rstrip("/")
        if not clean_base.endswith("/v1"):
            clean_base = f"{clean_base}/v1"

        self._client = OpenAI(api_key=api_key, base_url=clean_base, default_headers={"User-Agent": user_agent})
        self._model = model
        self._max_tokens = max_tokens
        self._temperature = temperature
        self._timeout = timeout
        self._insight_count = insight_count

    def summarise(
        self,
        story: StoryMetadata,
        content: Optional[ArticleContent],
        discussion: Optional[StoryDiscussion] = None,
    ) -> SummaryResult:
        """Produce a short summary and insight list for the provided story."""

        prompt = self._build_prompt(story, content, discussion)

        try:
            response = self._client.chat.completions.create(
                model=self._model,
                temperature=self._temperature,
                max_tokens=self._max_tokens,
                timeout=self._timeout,
                response_format={"type": "json_object"},
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are an analyst who produces concise briefings of Hacker News articles. "
                            "Respond ONLY with a valid JSON object: {\"summary\": string, \"insights\": [strings]}. "
                            "Do not include markdown, prose, or any text outside the JSON payload."
                        ),
                    },
                    {
                        "role": "user",
                        "content": prompt,
                    },
                ]
            )
        except Exception as exc:  # pragma: no cover - network errors
            raise SummaryError(f"DeepSeek request failed: {exc}") from exc

        try:
            content_text = response.choices[0].message.content or ""
        except (AttributeError, IndexError) as exc:  # pragma: no cover - unexpected schema
            raise SummaryError("Unexpected DeepSeek response format.") from exc

        summary, insights = self._parse_response(content_text)
        return SummaryResult(summary=summary, insights=insights)

    def summarise_comment_highlights(
        self,
        *,
        story_title: str,
        highlights: Sequence[DiscussionHighlight],
    ) -> List[HighlightSummary]:
        """Produce concise summaries/tags for individual comment highlights."""

        if not highlights:
            return []

        payload = {
            "story_title": story_title,
            "highlights": [
                {
                    "id": highlight.comment_id,
                    "author": highlight.author,
                    "score": highlight.score,
                    "depth": highlight.depth,
                    "reply_count": highlight.reply_count,
                    "text": highlight.text,
                }
                for highlight in highlights
            ],
        }

        try:
            response = self._client.chat.completions.create(
                model=self._model,
                temperature=min(self._temperature + 0.2, 1.0),
                max_tokens=self._max_tokens,
                timeout=self._timeout,
                response_format={"type": "json_object"},
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You analyse Hacker News comment highlights. "
                            "For each comment provide a one sentence summary capturing the viewpoint "
                            "(<=25 words) and optional short tags (1-3). Return JSON as "
                            "{\"highlights\": [{\"id\": int, \"summary\": string, \"tags\": [strings]}]}. "
                            "Tags may be empty when no clear label exists."
                        ),
                    },
                    {
                        "role": "user",
                        "content": json.dumps(payload, ensure_ascii=False),
                    },
                ],
            )
        except Exception as exc:  # pragma: no cover - network errors
            raise SummaryError(f"DeepSeek highlight labelling failed: {exc}") from exc

        try:
            content_text = response.choices[0].message.content or ""
        except (AttributeError, IndexError) as exc:  # pragma: no cover
            raise SummaryError("Unexpected response format from highlight labelling") from exc

        if not content_text.strip():
            raise SummaryError("DeepSeek returned empty highlight annotations")

        LOGGER.debug("Highlight annotation raw response: %s", content_text)

        try:
            parsed = json.loads(content_text)
        except json.JSONDecodeError as exc:
            raise SummaryError("Highlight annotation payload was not valid JSON") from exc

        entries = parsed.get("highlights") if isinstance(parsed, dict) else parsed
        if not isinstance(entries, list):
            raise SummaryError("Highlight annotation JSON missing 'highlights' list")

        results: List[HighlightSummary] = []
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            try:
                comment_id = int(entry.get("id"))
            except (TypeError, ValueError):
                continue
            summary_text = str(entry.get("summary") or "").strip()
            tags_raw = entry.get("tags") or []
            tags: List[str] = []
            if isinstance(tags_raw, list):
                for tag in tags_raw:
                    tag_str = str(tag).strip()
                    if tag_str:
                        tags.append(tag_str)
            if not summary_text:
                continue
            results.append(
                HighlightSummary(comment_id=comment_id, summary=summary_text, tags=tags)
            )

        return results

    def _build_prompt(
        self,
        story: StoryMetadata,
        content: Optional[ArticleContent],
        discussion: Optional[StoryDiscussion],
    ) -> str:
        lines = [
            f"Title: {story.title}",
            f"Link: {story.url}",
            f"Score: {story.score}",
            f"Author: {story.author}",
            f"CommentCount: {story.comment_count}",
        ]
        if content and content.text:
            lines.append("\nArticleSnippet:\n" + content.text)
        if discussion and discussion.highlights:
            lines.append("\nHighlightedComments:")
            for highlight in discussion.highlights:
                lines.append(
                    f"- ({highlight.score} points by {highlight.author}) {highlight.text}"
                )
        prompt = "\n".join(lines)
        prompt += (
            "\n\nGenerate a JSON object with keys 'summary' (<=120 words) and "
            f"'insights' (list with up to {self._insight_count} short bullet points)."
        )
        return prompt

    def _parse_response(self, content_text: str) -> tuple[str, List[str]]:
        cleaned = content_text.strip()
        if not cleaned:
            raise SummaryError("DeepSeek returned an empty summary.")

        try:
            payload = json.loads(cleaned)
            summary = str(payload.get("summary") or "").strip()
            insights_raw = payload.get("insights") or []
            insights = [str(item).strip() for item in insights_raw if str(item).strip()]
        except json.JSONDecodeError:
            LOGGER.warning("Falling back to raw summary text parsing.")
            summary = cleaned
            insights = []

        if not summary:
            summary = cleaned

        return summary, insights
