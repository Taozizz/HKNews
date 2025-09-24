"""Shared data models for the HKNews workflow."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class StoryMetadata:
    """Basic attributes describing a Hacker News story."""

    id: int
    title: str
    url: str
    score: int
    author: str
    comment_count: int
    discussion_url: str


@dataclass
class ArticleContent:
    """Represents raw and processed content fetched for a story."""

    source_url: str
    text: Optional[str] = None
    html: Optional[str] = None


@dataclass
class StoryDigest:
    """Aggregated data used when composing the final report."""

    metadata: StoryMetadata
    summary: Optional[str] = None
    insights: List[str] = field(default_factory=list)
    content: Optional[ArticleContent] = None
