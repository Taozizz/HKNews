from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from tools.fetch_comments import CommentHighlight, CommentThread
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
            if "reference" in url:
                return SimpleNamespace(
                    url=url,
                    status_code=200,
                    html="<html><body><p>Reference body</p></body></html>",
                    text="Reference body extracted for testing.",
                    summary="Reference summary snippet.",
                    metadata=DocumentMetadata(
                        title="Reference Article",
                        description="Extra context",
                        author="Ref Author",
                        published_at=datetime(2024, 3, 1, 2, 0, tzinfo=timezone.utc),
                        site_name="RefSite",
                        word_count=350,
                        reading_time_minutes=2,
                    ),
                    media=[],
                )
            return SimpleNamespace(
                url=url,
                status_code=200,
                html=(
                    "<html><body><article><p>Content preview</p>"
                    "<a href='https://references.dev/article'>Ref</a></article></body></html>"
                ),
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

    class StubFetchComments:
        def __init__(self, *args, **kwargs):
            pass

        def fetch_thread(self, story_id: int, *, limit: int, max_depth: int, min_score: int):
            highlights = [
                CommentHighlight(
                    id=98765,
                    author="commenter",
                    text="This approach scales well in production.",
                    score=42,
                    created_at=datetime(2024, 3, 1, 1, 0, tzinfo=timezone.utc),
                    depth=0,
                    url="https://news.ycombinator.com/item?id=98765",
                )
            ]
            return CommentThread(
                story_id=story_id,
                total_count=128,
                harvested_count=len(highlights),
                heat_score=512.0,
                highlights=highlights,
            )

    monkeypatch.setattr("agent.workflow.FetchHackerNews", StubFetchHackerNews)
    monkeypatch.setattr("agent.workflow.FetchContent", StubFetchContent)
    monkeypatch.setattr("agent.workflow.FetchComments", StubFetchComments)

    class StubSummariser:
        def __init__(self, *args, **kwargs):
            pass

        def summarise(self, metadata, content, discussion=None):
            return SummaryResult(
                summary="Stub summary for testing purposes.",
                insights=["Key insight A", "Key insight B"],
            )

    monkeypatch.setattr("agent.workflow.DeepSeekSummarizer", StubSummariser)
