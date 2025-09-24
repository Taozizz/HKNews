"""Prompt utilities guiding the HKNews autonomous agent."""

from __future__ import annotations

from dataclasses import dataclass
from textwrap import dedent
from typing import Iterable

from tools.fetch_hacker_news import HackerNewsItem

from .models import DecisionContext


TOOL_CATALOGUE: dict[str, str] = {
    "fetch_hacker_news": (
        "Use when you need the latest trending posts from Hacker News. "
        "Returns ordered items with rank, score, comment_count, author, "
        "age_minutes, discussion_url, and canonical link."
    ),
    "fetch_content": (
        "Fetch the primary article body for a story. Provides cleaned text, "
        "summary, author, published_at, site_name, and word counts to support ranking."
    ),
    "fetch_comments": (
        "Inspect the Hacker News discussion for a story. Returns total comment counts, "
        "heat scores, and high-signal highlights (author, score, excerpt)."
    ),
    "summarise_article": (
        "Call DeepSeek summariser to condense story content into a short narrative "
        "and actionable insights. Input must include metadata + optional article text."
    ),
    "summarise_comments": (
        "Condense high-signal discussion highlights into short takeaways and optional tags "
        "to surface the strongest viewpoints."
    ),
}


@dataclass(frozen=True)
class PromptBundle:
    """Container for the full prompt set delivered to the LLM orchestrator."""

    system: str
    user: str
    tools: str


def build_system_prompt(context: DecisionContext) -> str:
    """Generate the system prompt anchoring the agent's goal and constraints."""

    tools_section = "\n".join(
        f"- {name}: {description}" for name, description in TOOL_CATALOGUE.items()
    )
    return dedent(
        f"""
        You are HKNews Daily Digest, an autonomous researcher generating the most relevant
        Hacker News daily briefing. Plan proactively, call tools when you need fresh data,
        and deliver a concise Markdown report under {context.length_budget_words} words.

        Follow these guardrails:
        1. Always gather candidate stories via `fetch_hacker_news` before deciding.
        2. Consult `fetch_content` for primary sources when the URL looks substantive.
        3. Use `summarise_article` to refine longform text into shareable insights.
        4. When finalising the digest, respect the provided output constraints and
           include the strongest stories first.
        5. Log notable omissions or follow-up ideas in the closing section when the
           budget allows.

        Available tools:
        {tools_section}
        """
    ).strip()


def build_user_prompt(
    context: DecisionContext,
    candidates: Iterable[HackerNewsItem],
) -> str:
    """Create a user prompt containing run intent, history, and candidate signals."""

    history_section = "None" if not context.history else ", ".join(context.history)
    lines = [
        f"Run goal: {context.goal}",
        f"Run timestamp (UTC): {context.run_at.isoformat()}",
        f"Word budget: {context.length_budget_words}",
        f"Media budget: {context.media_budget}",
        f"Recently covered digests: {history_section}",
    ]

    if context.already_covered_ids:
        covered_ids = ", ".join(str(item) for item in context.already_covered_ids)
        lines.append(f"Previously covered story ids to avoid: {covered_ids}")
    if context.notes:
        lines.append(f"Operator notes: {context.notes}")

    candidate_lines = []
    for item in candidates:
        candidate_lines.append(
            (
                f"- Rank {item.rank} | Score {item.score} | Comments {item.comment_count} | "
                f"Age {item.age_minutes}m\n  Title: {item.title}\n  URL: {item.url or item.discussion_url}"
            )
        )

    if not candidate_lines:
        candidate_lines.append("- No candidates available; respond with diagnostics.")

    lines.append("")
    lines.append("Candidate stories:")
    lines.extend(candidate_lines)

    lines.append("")
    lines.append(
        "Deliverables: propose which stories to cover, note skipped items, then emit the "
        "final Markdown digest obeying the constraints."
    )

    return "\n".join(lines)


def build_prompt_bundle(
    context: DecisionContext,
    candidates: Iterable[HackerNewsItem],
) -> PromptBundle:
    """Assemble the complete prompt collection for agent planning."""

    system_prompt = build_system_prompt(context)
    user_prompt = build_user_prompt(context, candidates)
    tools_prompt = "\n".join(
        f"`{name}`\n{description}" for name, description in TOOL_CATALOGUE.items()
    )
    return PromptBundle(system=system_prompt, user=user_prompt, tools=tools_prompt)
