"""Shared data models for the HKNews workflow."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional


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
    rank: int
    submitted_at: datetime
    age_minutes: int


@dataclass
class ArticleContent:
    """Represents raw and processed content fetched for a story."""

    source_url: str
    text: Optional[str] = None
    html: Optional[str] = None
    summary: Optional[str] = None
    metadata: Optional["ContentMetadata"] = None
    media: List["MediaAsset"] = field(default_factory=list)
    references: List["ReferenceMaterial"] = field(default_factory=list)


@dataclass
class ContentMetadata:
    """Structured metadata extracted from an article document."""

    title: Optional[str] = None
    description: Optional[str] = None
    author: Optional[str] = None
    published_at: Optional[datetime] = None
    site_name: Optional[str] = None
    word_count: Optional[int] = None
    reading_time_minutes: Optional[int] = None


@dataclass
class MediaAsset:
    """Represents media artefacts extracted from article content."""

    kind: str
    source: str
    caption: Optional[str] = None
    language: Optional[str] = None
    text: Optional[str] = None


@dataclass
class ReferenceMaterial:
    """Represents a secondary link fetched for additional context."""

    url: str
    title: Optional[str]
    summary: Optional[str]
    site_name: Optional[str]
    word_count: Optional[int]
    reading_time_minutes: Optional[int]


@dataclass
class StoryDigest:
    """Aggregated data used when composing the final report."""

    metadata: StoryMetadata
    summary: Optional[str] = None
    insights: List[str] = field(default_factory=list)
    content: Optional[ArticleContent] = None
    discussion: Optional["StoryDiscussion"] = None


@dataclass
class DecisionContext:
    """Inputs that inform the autonomous agent when planning a run."""

    goal: str
    run_at: datetime
    length_budget_words: int
    history: List[str] = field(default_factory=list)
    already_covered_ids: List[int] = field(default_factory=list)
    notes: Optional[str] = None
    tool_catalogue: List[str] = field(default_factory=list)
    media_budget: int = 0
    structure_validation: bool = True


@dataclass
class DiscussionHighlight:
    """Summarised discussion snippet extracted from comments."""

    comment_id: int
    author: str
    score: int
    depth: int
    url: str
    text: str
    created_at: datetime
    reply_count: int = 0
    summary: Optional[str] = None
    tags: List[str] = field(default_factory=list)


@dataclass
class StoryDiscussion:
    """Comment metrics and highlights for a story."""

    total_comments: int
    harvested: int
    heat_score: float
    highlights: List[DiscussionHighlight] = field(default_factory=list)


@dataclass
class DecisionRecord:
    """Represents a logged decision when processing a story."""

    story_id: int
    title: str
    included: bool
    reason: str
    score: int
    timestamp: datetime
    references: int = 0


@dataclass
class PlannedToolCall:
    """Represents an intended tool invocation for dry-run previews."""

    name: str
    description: str
    inputs: Dict[str, object] = field(default_factory=dict)


@dataclass
class AgentToolStep:
    """LLM-planned tool invocation with rationale and arguments."""

    tool: str
    arguments: Dict[str, object] = field(default_factory=dict)
    rationale: Optional[str] = None


@dataclass
class AgentPlan:
    """Represents the execution plan returned by the planner."""

    selected_story_ids: List[int] = field(default_factory=list)
    tool_steps: List[AgentToolStep] = field(default_factory=list)
    omitted_story_reasons: Dict[int, str] = field(default_factory=dict)
    notes: Optional[str] = None
    raw_response: Optional[str] = None
