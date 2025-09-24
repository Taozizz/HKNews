"""DeepSeek-powered summarisation utilities for HKNews."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import List, Optional

from agent.models import ArticleContent, StoryDiscussion, StoryMetadata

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
