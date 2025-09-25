"""AI-powered report generation utilities for HKNews."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import List, Iterable

from agent.models import StoryDigest

LOGGER = logging.getLogger("hknews.tools.report_generator")

try:  # pragma: no cover - optional dependency
    from openai import OpenAI
except ImportError:  # pragma: no cover - optional dependency
    OpenAI = None  # type: ignore


class ReportGenerationError(RuntimeError):
    """Raised when the report generator fails to produce output."""


@dataclass
class GeneratedReport:
    """AI-generated report content."""

    title: str
    content: str


class AIReportGenerator:
    """Client for generating comprehensive reports via AI."""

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
    ) -> None:
        if OpenAI is None:
            raise ReportGenerationError("OpenAI SDK is required. Install it with 'pip install openai'.")
        if not api_key:
            raise ReportGenerationError("API key is required for report generation.")
        if not base_url:
            raise ReportGenerationError("Base URL must be configured.")
        if not base_url.startswith("http://") and not base_url.startswith("https://"):
            raise ReportGenerationError("Base URL must include http:// or https://.")

        clean_base = base_url.rstrip("/")
        if not clean_base.endswith("/v1"):
            clean_base = f"{clean_base}/v1"

        self._client = OpenAI(api_key=api_key, base_url=clean_base, default_headers={"User-Agent": user_agent})
        self._model = model
        self._max_tokens = max_tokens
        self._temperature = temperature
        self._timeout = timeout

    def generate_report(
        self,
        digests: Iterable[StoryDigest],
        min_score: int,
        summarization_enabled: bool,
    ) -> GeneratedReport:
        """Generate a comprehensive report from story digests."""

        digests_list = list(digests)
        prompt = self._build_prompt(digests_list, min_score, summarization_enabled)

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
                            "You are a professional tech journalist who creates comprehensive, engaging reports "
                            "for a professional technology journal from carefully curated Hacker News stories. "
                            "All stories have been pre-filtered to ensure they are technology-related and worthy "
                            "of professional coverage. Your reports should be well-structured, insightful, "
                            "and highlight key trends and important tech developments. "
                            "Respond ONLY with a valid JSON object: {\"title\": string, \"content\": string}. "
                            "The content should be in Markdown format with proper headings and structure. "
                            "Do not include markdown code blocks around the JSON response."
                        ),
                    },
                    {
                        "role": "user",
                        "content": prompt,
                    },
                ]
            )
        except Exception as exc:  # pragma: no cover - network errors
            raise ReportGenerationError(f"AI request failed: {exc}") from exc

        try:
            content_text = response.choices[0].message.content or ""
        except (AttributeError, IndexError) as exc:  # pragma: no cover - unexpected schema
            raise ReportGenerationError("Unexpected AI response format.") from exc

        return self._parse_response(content_text)

    def _build_prompt(
        self,
        digests: List[StoryDigest],
        min_score: int,
        summarization_enabled: bool,
    ) -> str:
        """Build the prompt for AI report generation."""
        lines = [
            "Create a comprehensive tech report from the following Hacker News stories:",
            "",
            "Report Parameters:",
            f"- Number of stories: {len(digests)}",
            f"- Minimum score threshold: {min_score}",
            f"- AI summarization: {'Enabled' if summarization_enabled else 'Disabled'}",
            "",
            "Stories to analyze:",
        ]

        for idx, digest in enumerate(digests, start=1):
            meta = digest.metadata
            lines.append(f"\n--- Story {idx} ---")
            lines.append(f"Title: {meta.title}")
            lines.append(f"URL: {meta.url}")
            lines.append(f"Score: {meta.score}")
            lines.append(f"Author: {meta.author}")
            lines.append(f"Comments: {meta.comment_count}")

            if digest.summary:
                lines.append(f"Summary: {digest.summary}")

            if digest.insights:
                lines.append("Key Insights:")
                for insight in digest.insights:
                    lines.append(f"  • {insight}")

            if digest.content and digest.content.text:
                # Limit content preview to avoid overwhelming the prompt
                preview = digest.content.text.strip()[:500]
                lines.append(f"Content Preview: {preview}...")

        lines.extend([
            "",
            "Generate a JSON response with:",
            "- 'title': A compelling title for this tech report",
            "- 'content': A comprehensive Markdown report that includes:",
            "  * Executive summary of key trends",
            "  * Detailed analysis of the most important stories",
            "  * Technical insights and implications",
            "  * Notable discussions and community reactions",
            "  * Conclusion with key takeaways",
            "",
            "Make the report engaging, informative, and suitable for tech professionals.",
        ])

        return "\n".join(lines)

    def _parse_response(self, content_text: str) -> GeneratedReport:
        """Parse the AI response into a structured report."""
        cleaned = content_text.strip()
        if not cleaned:
            raise ReportGenerationError("AI returned empty content.")

        try:
            payload = json.loads(cleaned)
            title = str(payload.get("title", "HKNews Report")).strip()
            content = str(payload.get("content", "")).strip()
        except json.JSONDecodeError:
            LOGGER.warning("Failed to parse JSON response, using raw content.")
            # Fallback: treat the entire response as content
            title = "HKNews Report"
            content = cleaned

        if not content:
            raise ReportGenerationError("AI generated empty report content.")

        return GeneratedReport(title=title, content=content)