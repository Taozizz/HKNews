from __future__ import annotations

import pytest

from tools.fetch_comments import CommentHighlight, FetchComments, FetchCommentsError


def test_fetch_comments_returns_heat_and_highlights(monkeypatch):
    fetcher = FetchComments()

    story_payload = {
        "kids": [111, 222],
        "descendants": 6,
    }
    comment_map = {
        111: {
            "by": "alice",
            "text": "<p>Primary insight</p>",
            "score": 12,
            "time": 1710000100,
            "kids": [333],
        },
        222: {
            "by": "bob",
            "text": "<p>Needs work</p>",
            "score": 1,
            "time": 1710000200,
            "kids": [],
        },
        333: {
            "by": "carol",
            "text": "<p>Follow-up link</p>",
            "score": 9,
            "time": 1710000300,
            "kids": [],
        },
    }

    def fake_request(self, client, path):
        if path == "item/123.json":
            return story_payload
        comment_id = int(path.split("/")[1].split(".")[0])
        return comment_map[comment_id]

    monkeypatch.setattr(FetchComments, "_request_json", fake_request)

    thread = fetcher.fetch_thread(123, limit=2, max_depth=2, min_score=5)

    assert thread.story_id == 123
    assert thread.total_count == 6
    assert thread.harvested_count == 2
    assert thread.highlights[0].author == "alice"
    assert isinstance(thread.highlights[0], CommentHighlight)
    assert thread.highlights[0].text == "Primary insight"
    # low-score comment should be skipped but child picked up
    assert any(highlight.author == "carol" for highlight in thread.highlights)
    # heat score should be > 0 and based on harvested comments
    assert thread.heat_score > 0


def test_fetch_comments_raises_after_failures(monkeypatch):
    fetcher = FetchComments(max_retries=1)

    def fake_request(self, client, path):  # pragma: no cover - invoked directly
        raise FetchCommentsError("boom")

    monkeypatch.setattr(FetchComments, "_request_json", fake_request)

    with pytest.raises(FetchCommentsError):
        fetcher.fetch_thread(999, limit=1, max_depth=1, min_score=0)
