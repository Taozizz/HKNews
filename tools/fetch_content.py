"""Utilities for downloading and extracting article content."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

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


class FetchContent:
    """Simple HTTP client for retrieving article bodies."""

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
                    extracted = self._extract_text(html_body)
                    return FetchedContent(
                        url=str(response.url),
                        status_code=response.status_code,
                        html=html_body,
                        text=extracted,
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
    def _extract_text(html_body: str) -> str:
        """Convert raw HTML to a trimmed text excerpt."""

        soup = BeautifulSoup(html_body, "html.parser")
        text = soup.get_text(" ", strip=True)
        if len(text) > 1200:
            return text[:1197] + "..."
        return text
