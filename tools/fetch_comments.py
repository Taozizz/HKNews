"""Utilities for retrieving Hacker News comment discussions."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable, List

import httpx

LOGGER = logging.getLogger("hknews.tools.fetch_comments")


class FetchCommentsError(RuntimeError):
    """Raised when the Hacker News comments cannot be retrieved."""


@dataclass
class CommentHighlight:
    """Represents a comment excerpt surfaced for the digest."""

    id: int
    author: str
    text: str
    score: int
    created_at: datetime
    depth: int
    url: str
    reply_count: int = 0


@dataclass
class CommentThread:
    """Aggregated discussion metrics for a Hacker News story."""

    story_id: int
    total_count: int
    harvested_count: int
    heat_score: float
    highlights: List[CommentHighlight]


class FetchComments:
    """Client for pulling Hacker News comment trees with simple heuristics."""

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

    def fetch_thread(
        self,
        story_id: int,
        *,
        limit: int,
        max_depth: int,
        min_score: int,
    ) -> CommentThread:
        """Return sampled comments and metrics for a story discussion."""

        with httpx.Client(
            base_url=self.base_url,
            headers=self._headers,
            timeout=self._timeout,
        ) as client:
            story_payload = self._request_json(client, f"item/{story_id}.json")
            if not isinstance(story_payload, dict):
                raise FetchCommentsError(f"Story {story_id} has no comment metadata.")
            root_kids = story_payload.get("kids") or []
            if not isinstance(root_kids, Iterable):
                root_kids = []

            highlights: List[CommentHighlight] = []
            total_count = int(story_payload.get("descendants") or 0)

            queue: List[tuple[int, int]] = []
            for kid in root_kids:
                if isinstance(kid, int):
                    queue.append((kid, 0))

            while queue and len(highlights) < limit:
                comment_id, depth = queue.pop(0)
                if depth > max_depth:
                    continue
                comment_payload = self._request_json(client, f"item/{comment_id}.json")
                if not isinstance(comment_payload, dict):
                    continue
                if comment_payload.get("deleted") or comment_payload.get("dead"):
                    continue
                author = str(comment_payload.get("by") or "unknown")
                text_raw = comment_payload.get("text") or ""
                if not isinstance(text_raw, str):
                    continue
                score = int(comment_payload.get("score") or 0)
                if score < min_score:
                    # still traverse children for potential high-score replies
                    kids = comment_payload.get("kids") or []
                    for kid in kids:
                        if isinstance(kid, int):
                            queue.append((kid, depth + 1))
                    continue

                reply_candidates = [
                    kid for kid in (comment_payload.get("kids") or []) if isinstance(kid, int)
                ]
                created_at = datetime.fromtimestamp(
                    int(comment_payload.get("time") or 0), tz=timezone.utc
                )
                url = f"https://news.ycombinator.com/item?id={comment_id}"
                highlights.append(
                    CommentHighlight(
                        id=comment_id,
                        author=author,
                        text=self._clean_text(text_raw),
                        score=score,
                        created_at=created_at,
                        depth=depth,
                        url=url,
                        reply_count=len(reply_candidates),
                    )
                )

                for kid in reply_candidates:
                    queue.append((kid, depth + 1))

            heat_score = 0.0
            if total_count:
                avg_score = sum(item.score for item in highlights) / max(len(highlights), 1)
                heat_score = round((avg_score + len(highlights)) * (total_count / 10), 2)

            return CommentThread(
                story_id=story_id,
                total_count=total_count,
                harvested_count=len(highlights),
                heat_score=heat_score,
                highlights=highlights,
            )

    def _request_json(self, client: httpx.Client, path: str) -> object:
        attempt = 0
        backoff = 1.0
        last_error: Exception | None = None
        while attempt < self._max_attempts:
            attempt += 1
            try:
                response = client.get(path)
                response.raise_for_status()
                return response.json()
            except (httpx.RequestError, httpx.HTTPStatusError) as exc:  # pragma: no cover
                last_error = exc
                LOGGER.warning(
                    "Comment request failed (path=%s, attempt=%s/%s): %s",
                    path,
                    attempt,
                    self._max_attempts,
                    exc,
                )
                if attempt >= self._max_attempts:
                    break
                time.sleep(min(backoff, 5.0))
                backoff *= 2

        raise FetchCommentsError(f"Failed to fetch {path}") from last_error

    @staticmethod
    def _clean_text(raw: str) -> str:
        return raw.replace("<p>", "\n").replace("<i>", "").replace("</i>", "").replace("</p>", "").strip()
