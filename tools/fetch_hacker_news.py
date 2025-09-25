"""Utilities for fetching Hacker News metadata."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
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
            for story_id in story_ids:
                if len(items) >= limit:
                    LOGGER.debug("已收集够目标数量的故事 (%s)，停止获取", limit)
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
                    LOGGER.debug("Story %s score (%s) below threshold (%s), skipping", story_id, score, min_score)
                    continue

                title = str(item_data.get("title") or "Untitled")
                author = str(item_data.get("by") or "unknown")
                url = item_data.get("url") if isinstance(item_data.get("url"), str) else None
                comment_count = int(item_data.get("descendants") or 0)
                ts = int(item_data.get("time") or 0)

                items.append(
                    HackerNewsItem(
                        id=story_id,
                        title=title,
                        url=url,
                        score=score,
                        author=author,
                        comment_count=comment_count,
                        time=ts,
                    )
                )

                LOGGER.debug("✅ 收集到故事: %s (score: %s)", title[:50], score)

        return items

    def fetch_top_story_ids(self) -> List[int]:
        """获取 topstories 的 ID 列表"""
        with httpx.Client(
            base_url=self.base_url,
            headers=self._headers,
            timeout=self._timeout,
        ) as client:
            story_ids = self._request_json(client, "topstories.json")
            LOGGER.info("获取的数量",len(story_ids))
            if not isinstance(story_ids, list):
                raise FetchHackerNewsError("Unexpected response when listing top stories.")
            return [int(sid) for sid in story_ids if isinstance(sid, int)]

    def fetch_single_story(self, story_id: int) -> HackerNewsItem | None:
        """获取单个故事的详细信息"""
        with httpx.Client(
            base_url=self.base_url,
            headers=self._headers,
            timeout=self._timeout,
        ) as client:
            try:
                item_data = self._request_json(client, f"item/{story_id}.json")
            except FetchHackerNewsError as exc:
                LOGGER.warning("Failed to fetch story %s: %s", story_id, exc)
                return None

            if not isinstance(item_data, dict):
                return None
            if item_data.get("type") != "story":
                return None

            title = str(item_data.get("title") or "Untitled")
            author = str(item_data.get("by") or "unknown")
            url = item_data.get("url") if isinstance(item_data.get("url"), str) else None
            score = int(item_data.get("score") or 0)
            comment_count = int(item_data.get("descendants") or 0)
            ts = int(item_data.get("time") or 0)

            return HackerNewsItem(
                id=story_id,
                title=title,
                url=url,
                score=score,
                author=author,
                comment_count=comment_count,
                time=ts,
            )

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
