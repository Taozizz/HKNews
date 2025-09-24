"""Utilities for downloading and extracting article content."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import datetime
from email.utils import parsedate_to_datetime
import math
from typing import List

import httpx
from bs4 import BeautifulSoup

LOGGER = logging.getLogger("hknews.tools.fetch_content")


class FetchContentError(RuntimeError):
    """Raised when a remote document cannot be retrieved."""


@dataclass
class FetchedContent:
    """Represents the result of fetching and parsing a web document."""

    url: str
    status_code: int
    html: str
    text: str
    summary: str
    metadata: "DocumentMetadata"
    media: List["FetchedMedia"]


@dataclass
class FetchedMedia:
    """Extracted media artefact such as an image or code block."""

    kind: str
    source: str
    caption: str | None = None
    language: str | None = None
    text: str | None = None


@dataclass
class DocumentMetadata:
    """Structured metadata extracted from an article."""

    title: str | None = None
    description: str | None = None
    author: str | None = None
    published_at: datetime | None = None
    site_name: str | None = None
    word_count: int | None = None
    reading_time_minutes: int | None = None


class FetchContent:
    """Simple HTTP client for retrieving article bodies."""

    MAX_TEXT_LENGTH = 6000

    def __init__(
        self,
        *,
        timeout: float = 10.0,
        max_retries: int = 3,
        user_agent: str = "HKNews-Agent/0.1",
    ) -> None:
        self._timeout = timeout
        self._max_attempts = max(1, max_retries)
        self._headers = {
            "User-Agent": user_agent,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }

    def fetch(self, url: str) -> FetchedContent:
        """Download the remote document and return cleaned text."""

        attempt = 0
        backoff: float = 1.0
        last_error: Exception | None = None
        while attempt < self._max_attempts:
            attempt += 1
            try:
                with httpx.Client(
                    headers=self._headers,
                    timeout=self._timeout,
                    follow_redirects=True,
                ) as client:
                    response = client.get(url)
                    response.raise_for_status()
                    html_body = response.text
                    extracted_text, metadata, media_assets = self._extract_text_and_metadata(html_body)
                    summary = self._build_summary(extracted_text)
                    if metadata.word_count is None and extracted_text:
                        metadata.word_count = len(extracted_text.split())
                    if metadata.word_count:
                        metadata.reading_time_minutes = max(1, math.ceil(metadata.word_count / 200))
                    if len(extracted_text) > self.MAX_TEXT_LENGTH:
                        truncated = extracted_text[: self.MAX_TEXT_LENGTH].rsplit(" ", 1)[0]
                        extracted_text = truncated + " ..."
                    return FetchedContent(
                        url=str(response.url),
                        status_code=response.status_code,
                        html=html_body,
                        text=extracted_text,
                        summary=summary,
                        metadata=metadata,
                        media=media_assets,
                    )
            except (httpx.RequestError, httpx.HTTPStatusError) as exc:  # pragma: no cover - network errors
                last_error = exc
                LOGGER.warning(
                    "Content fetch failed (url=%s, attempt=%s/%s): %s",
                    url,
                    attempt,
                    self._max_attempts,
                    exc,
                )
                if attempt >= self._max_attempts:
                    break
                time.sleep(min(backoff, 5.0))
                backoff *= 2

        raise FetchContentError(f"Failed to fetch content from {url}") from last_error

    @staticmethod
    def _extract_text_and_metadata(html_body: str) -> tuple[str, DocumentMetadata, List["FetchedMedia"]]:
        """Convert raw HTML to cleaned text while collecting metadata and media."""

        soup = BeautifulSoup(html_body, "html.parser")

        for selector in ("script", "style", "noscript", "iframe", "svg"):
            for element in soup.find_all(selector):
                element.decompose()

        for element in soup.select("header, footer, nav, form, aside"):
            element.decompose()

        for element in soup.find_all(attrs={"role": "navigation"}):
            element.decompose()

        text = " ".join(fragment.strip() for fragment in soup.stripped_strings if fragment.strip())

        metadata = DocumentMetadata(
            title=FetchContent._first_meta(
                soup,
                ["og:title", "twitter:title", "headline", "title"],
                fallback=soup.title.get_text(strip=True) if soup.title else None,
            ),
            description=FetchContent._first_meta(
                soup,
                ["description", "og:description", "twitter:description"],
            ),
            author=FetchContent._first_meta(
                soup,
                ["author", "article:author", "og:author", "twitter:creator"],
            ),
            published_at=FetchContent._parse_datetime(
                FetchContent._first_meta(
                    soup,
                    [
                        "article:published_time",
                        "og:published_time",
                        "pubdate",
                        "date",
                        "dc.date",
                    ],
                )
            ),
            site_name=FetchContent._first_meta(soup, ["og:site_name", "application-name"]),
        )

        media_assets = FetchContent._extract_media(soup)

        return text, metadata, media_assets

    @staticmethod
    def _first_meta(soup: BeautifulSoup, keys, fallback: str | None = None) -> str | None:
        for key in keys:
            tag = soup.find("meta", attrs={"name": key})
            if tag is None:
                tag = soup.find("meta", attrs={"property": key})
            if tag is None:
                tag = soup.find(attrs={"itemprop": key})
            if tag is not None:
                content = tag.get("content") or tag.get("value")
                if content:
                    stripped = content.strip()
                    if stripped:
                        return stripped
        return fallback

    @staticmethod
    def _parse_datetime(raw: str | None) -> datetime | None:
        if not raw:
            return None
        value = raw.strip()
        if not value:
            return None
        normalized = value.replace("Z", "+00:00")
        try:
            return datetime.fromisoformat(normalized)
        except ValueError:
            try:
                return parsedate_to_datetime(value)
            except (TypeError, ValueError):
                return None

    @staticmethod
    def _build_summary(text: str, max_words: int = 80) -> str:
        if not text:
            return ""
        words = text.split()
        if len(words) <= max_words:
            return " ".join(words)
        clipped = " ".join(words[:max_words])
        return f"{clipped} ..."

    @staticmethod
    def _extract_media(soup: BeautifulSoup, limit: int = 6) -> List["FetchedMedia"]:
        assets: List[FetchedMedia] = []

        for img in soup.find_all("img"):
            if len(assets) >= limit:
                break
            src = img.get("src") or ""
            src = src.strip()
            if not src:
                continue
            caption = img.get("alt") or img.get("title")
            assets.append(
                FetchedMedia(
                    kind="image",
                    source=src,
                    caption=caption.strip() if isinstance(caption, str) else None,
                    text=None,
                )
            )

        for pre in soup.find_all("pre"):
            if len(assets) >= limit:
                break
            code_text = pre.get_text("\n", strip=True)
            if not code_text:
                continue
            language = None
            classes = pre.get("class")
            if isinstance(classes, list):
                for item in classes:
                    if item.startswith("language-"):
                        language = item.split("-", 1)[1]
                        break
            assets.append(
                FetchedMedia(
                    kind="code",
                    source="",
                    caption="Code snippet",
                    language=language,
                    text=code_text[:1000],
                )
            )
            if len(assets) >= limit:
                break

        return assets
