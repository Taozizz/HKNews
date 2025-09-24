from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from tools.fetch_content import DocumentMetadata, FetchedMedia
from tools.fetch_hacker_news import HackerNewsItem
from tools.summary import SummaryResult


@pytest.fixture(autouse=True)
def stub_fetch_tools(monkeypatch):
    """Provide deterministic fetcher implementations during tests."""

    sample_items = [
        HackerNewsItem(
            id=123456,
            title="Testing Autonomous Agent Pipelines",
            url="https://example.com/agents",
            score=320,
            author="hknews",
            comment_count=48,
            time=1710000000,
            rank=1,
            discussion_url="https://news.ycombinator.com/item?id=123456",
            submitted_at=datetime(2024, 3, 1, 0, 0, tzinfo=timezone.utc),
            age_minutes=120,
        )
    ]

    class StubFetchHackerNews:
        def __init__(self, *args, **kwargs):
            pass

        def fetch_top_stories(self, *, limit: int, min_score: int):
            if min_score > sample_items[0].score:
                return []
            return sample_items[: max(0, min(limit, len(sample_items)))]

    class StubFetchContent:
        def __init__(self, *args, **kwargs):
            pass

        def fetch(self, url: str):
            return SimpleNamespace(
                url=url,
                status_code=200,
                html="<html><body><article><p>Content preview</p></article></body></html>",
                text="Content preview extracted for testing.",
                summary="Short summary of the fetched content.",
                metadata=DocumentMetadata(
                    title="Testing Autonomous Agent Pipelines",
                    description="A walkthrough of automated news agents.",
                    author="Example Author",
                    published_at=datetime(2024, 3, 1, 0, 0, tzinfo=timezone.utc),
                    site_name="Example",
                    word_count=5,
                    reading_time_minutes=1,
                ),
                media=[
                    FetchedMedia(
                        kind="image",
                        source="https://example.com/preview.png",
                        caption="Architecture diagram",
                    ),
                    FetchedMedia(
                        kind="code",
                        source="",
                        caption="Bootstrap script",
                        language="python",
                        text="print('hello world')",
                    ),
                ],
            )

    monkeypatch.setattr("agent.workflow.FetchHackerNews", StubFetchHackerNews)
    monkeypatch.setattr("agent.workflow.FetchContent", StubFetchContent)

    class StubSummariser:
        def __init__(self, *args, **kwargs):
            pass

        def summarise(self, metadata, content):
            return SummaryResult(
                summary="Stub summary for testing purposes.",
                insights=["Key insight A", "Key insight B"],
            )

    monkeypatch.setattr("agent.workflow.DeepSeekSummarizer", StubSummariser)
