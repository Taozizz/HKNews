"""Utilities for fetching Hacker News metadata."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable, List

import httpx

LOGGER = logging.getLogger("hknews.tools.fetch_hn")


class FetchHackerNewsError(RuntimeError):
    """Raised when the Hacker News API request cannot be fulfilled."""


@dataclass
class HackerNewsItem:
    """Represents a story entry returned by the Hacker News API."""

    id: int
    title: str
    url: str | None
    score: int
    author: str
    comment_count: int
    time: int
    rank: int
    discussion_url: str
    submitted_at: datetime
    age_minutes: int


class FetchHackerNews:
    """Client for retrieving trending Hacker News stories."""

    base_url = "https://hacker-news.firebaseio.com/v0"

    def __init__(
        self,
        *,
        timeout: float = 10.0,
        max_retries: int = 3,
        user_agent: str = "HKNews-Agent/0.1",
    ) -> None:
        self._timeout = timeout
        self._max_attempts = max(1, max_retries)
        self._headers = {"User-Agent": user_agent}

    def fetch_top_stories(
        self,
        *,
        limit: int,
        min_score: int,
    ) -> List[HackerNewsItem]:
        """Return the top stories filtered by score and capped by limit."""

        with httpx.Client(
            base_url=self.base_url,
            headers=self._headers,
            timeout=self._timeout,
        ) as client:
            story_ids = self._request_json(client, "topstories.json")
            if not isinstance(story_ids, Iterable):
                raise FetchHackerNewsError("Unexpected response when listing top stories.")

            items: List[HackerNewsItem] = []
            now_utc = datetime.now(tz=timezone.utc)
            for rank, story_id in enumerate(story_ids, start=1):
                if len(items) >= limit:
                    break
                if not isinstance(story_id, int):
                    continue
                try:
                    item_data = self._request_json(client, f"item/{story_id}.json")
                except FetchHackerNewsError as exc:
                    LOGGER.warning("Skipping story %s due to fetch error: %s", story_id, exc)
                    continue
                if not isinstance(item_data, dict):
                    continue
                if item_data.get("type") != "story":
                    continue

                score = int(item_data.get("score") or 0)
                if score < min_score:
                    continue

                title = str(item_data.get("title") or "Untitled")
                author = str(item_data.get("by") or "unknown")
                url = item_data.get("url") if isinstance(item_data.get("url"), str) else None
                comment_count = int(item_data.get("descendants") or 0)
                ts = int(item_data.get("time") or 0)
                submitted_at = datetime.fromtimestamp(ts, tz=timezone.utc)
                age_minutes = max(0, int((now_utc - submitted_at).total_seconds() // 60))
                discussion_url = f"https://news.ycombinator.com/item?id={story_id}"

                items.append(
                    HackerNewsItem(
                        id=story_id,
                        title=title,
                        url=url,
                        score=score,
                        author=author,
                        comment_count=comment_count,
                        time=ts,
                        rank=rank,
                        discussion_url=discussion_url,
                        submitted_at=submitted_at,
                        age_minutes=age_minutes,
                    )
                )

        items.sort(key=lambda item: item.score, reverse=True)
        return items

    def _request_json(self, client: httpx.Client, path: str) -> object:
        """Execute a GET request with simple retry handling."""

        attempt = 0
        backoff: float = 1.0
        last_error: Exception | None = None
        while attempt < self._max_attempts:
            attempt += 1
            try:
                response = client.get(path)
                response.raise_for_status()
                return response.json()
            except (httpx.RequestError, httpx.HTTPStatusError) as exc:  # pragma: no cover - network errors
                last_error = exc
                LOGGER.warning(
                    "Hacker News request failed (path=%s, attempt=%s/%s): %s",
                    path,
                    attempt,
                    self._max_attempts,
                    exc,
                )
                if attempt >= self._max_attempts:
                    break
                time.sleep(min(backoff, 5.0))
                backoff *= 2

        raise FetchHackerNewsError(f"Failed to fetch {path}") from last_error
