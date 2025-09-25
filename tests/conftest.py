from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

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
                html="<html><body><p>Content preview</p></body></html>",
                text="Content preview extracted for testing.",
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

    class StubTechContentFilter:
        def __init__(self, *args, **kwargs):
            pass

        def is_tech_worthy(self, story, content_preview=None):
            from tools.content_filter import ContentAnalysis
            # Always return tech-worthy for testing
            return ContentAnalysis(
                is_tech_related=True,
                confidence_score=0.9,
                tech_categories=["Testing", "Development"],
                reason="Stub filter for testing"
            )

        def should_include_in_journal(self, analysis):
            return analysis.is_tech_related and analysis.confidence_score >= 0.7

    monkeypatch.setattr("agent.workflow.TechContentFilter", StubTechContentFilter)
