"""AI-powered tech content filtering utilities for HKNews."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Optional

from agent.models import StoryMetadata

LOGGER = logging.getLogger("hknews.tools.content_filter")

try:  # pragma: no cover - optional dependency
    from openai import OpenAI
except ImportError:  # pragma: no cover - optional dependency
    OpenAI = None  # type: ignore


class ContentFilterError(RuntimeError):
    """Raised when the content filter fails to analyze content."""


@dataclass
class ContentAnalysis:
    """Analysis result for tech content filtering."""

    is_tech_related: bool
    confidence_score: float  # 0.0 to 1.0
    tech_categories: list[str]  # e.g., ["AI/ML", "Web Development", "DevOps"]
    reason: str  # Brief explanation of the decision


class TechContentFilter:
    """AI-powered filter to determine if content is tech-related and professional journal worthy."""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        model: str,
        temperature: float = 0.1,  # Lower temperature for more consistent filtering
        timeout: float = 15.0,
        user_agent: str = "HKNews-Agent/0.1",
        min_confidence_threshold: float = 0.7,
    ) -> None:
        if OpenAI is None:
            raise ContentFilterError("OpenAI SDK is required. Install it with 'pip install openai'.")
        if not api_key:
            raise ContentFilterError("API key is required for content filtering.")
        if not base_url:
            raise ContentFilterError("Base URL must be configured.")
        if not base_url.startswith("http://") and not base_url.startswith("https://"):
            raise ContentFilterError("Base URL must include http:// or https://.")

        clean_base = base_url.rstrip("/")
        if not clean_base.endswith("/v1"):
            clean_base = f"{clean_base}/v1"

        self._client = OpenAI(api_key=api_key, base_url=clean_base, default_headers={"User-Agent": user_agent})
        self._model = model
        self._temperature = temperature
        self._timeout = timeout
        self._min_confidence_threshold = min_confidence_threshold

    def is_tech_worthy(
        self,
        story: StoryMetadata,
        content_preview: Optional[str] = None,
    ) -> ContentAnalysis:
        """Analyze if the story is tech-related and worthy of a professional tech journal."""

        prompt = self._build_analysis_prompt(story, content_preview)

        try:
            response = self._client.chat.completions.create(
                model=self._model,
                temperature=self._temperature,
                max_tokens=300,  # Keep response concise
                timeout=self._timeout,
                response_format={"type": "json_object"},
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are a tech content curator for a professional technology journal. "
                            "Your job is to determine if a story is tech-related and worthy of inclusion. "
                            "Consider: software development, AI/ML, cybersecurity, cloud computing, DevOps, "
                            "data science, hardware, startups (if tech-focused), open source, programming languages, "
                            "tech industry news, emerging technologies, etc. "
                            "Respond ONLY with a valid JSON object: "
                            "{\"is_tech_related\": boolean, \"confidence_score\": float, \"tech_categories\": [strings], \"reason\": string}. "
                            "Confidence score should be 0.0-1.0. Categories should be specific tech areas."
                        ),
                    },
                    {
                        "role": "user",
                        "content": prompt,
                    },
                ]
            )
        except Exception as exc:  # pragma: no cover - network errors
            raise ContentFilterError(f"AI content analysis failed: {exc}") from exc

        try:
            content_text = response.choices[0].message.content or ""
        except (AttributeError, IndexError) as exc:  # pragma: no cover - unexpected schema
            raise ContentFilterError("Unexpected AI response format.") from exc

        return self._parse_analysis(content_text)

    def should_include_in_journal(self, analysis: ContentAnalysis) -> bool:
        """Determine if content should be included based on analysis and thresholds."""
        return (
            analysis.is_tech_related
            and analysis.confidence_score >= self._min_confidence_threshold
        )

    def _build_analysis_prompt(
        self,
        story: StoryMetadata,
        content_preview: Optional[str] = None,
    ) -> str:
        """Build the prompt for tech content analysis."""
        lines = [
            "Analyze this Hacker News story for tech relevance:",
            "",
            f"Title: {story.title}",
            f"URL: {story.url}",
            f"Score: {story.score}",
            f"Author: {story.author}",
            f"Comments: {story.comment_count}",
        ]

        if content_preview:
            # Limit content preview to avoid overwhelming the prompt
            preview = content_preview.strip()[:800]
            lines.extend([
                "",
                "Content Preview:",
                preview + ("..." if len(content_preview.strip()) > 800 else ""),
            ])

        lines.extend([
            "",
            "Determine if this story is:",
            "1. Technology-related (software, hardware, AI, cybersecurity, etc.)",
            "2. Worthy of a professional tech journal",
            "3. Provide confidence score (0.0-1.0)",
            "4. List specific tech categories it covers",
            "5. Brief reason for your decision",
        ])

        return "\n".join(lines)

    def _parse_analysis(self, content_text: str) -> ContentAnalysis:
        """Parse the AI analysis response."""
        cleaned = content_text.strip()
        if not cleaned:
            raise ContentFilterError("AI returned empty analysis.")

        try:
            payload = json.loads(cleaned)
            is_tech_related = bool(payload.get("is_tech_related", False))
            confidence_score = float(payload.get("confidence_score", 0.0))
            tech_categories = [str(cat).strip() for cat in payload.get("tech_categories", [])]
            reason = str(payload.get("reason", "No reason provided")).strip()
        except (json.JSONDecodeError, ValueError, TypeError):
            LOGGER.warning("Failed to parse JSON analysis response, defaulting to non-tech")
            # Fallback: assume not tech-related if we can't parse
            return ContentAnalysis(
                is_tech_related=False,
                confidence_score=0.0,
                tech_categories=[],
                reason="Failed to parse AI analysis response"
            )

        # Validate and clamp confidence score
        confidence_score = max(0.0, min(1.0, confidence_score))

        return ContentAnalysis(
            is_tech_related=is_tech_related,
            confidence_score=confidence_score,
            tech_categories=tech_categories,
            reason=reason or "No reason provided"
        )