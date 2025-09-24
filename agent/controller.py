"""Planner/controller logic that delegates workflow decisions to an LLM."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import List, Sequence

from .config import AppSettings
from .models import AgentPlan, AgentToolStep, DecisionContext
from .prompts import TOOL_CATALOGUE
from tools.fetch_hacker_news import HackerNewsItem

LOGGER = logging.getLogger("hknews.controller")

try:  # pragma: no cover - optional dependency
    from openai import OpenAI
except ImportError:  # pragma: no cover - optional dependency
    OpenAI = None  # type: ignore


class PlannerError(RuntimeError):
    """Raised when the planner backend cannot return a usable plan."""


def _is_placeholder(value: str | None) -> bool:
    if not value:
        return True
    stripped = value.strip()
    return stripped.startswith("${") and stripped.endswith("}")


@dataclass(frozen=True)
class _PlannerCapabilities:
    content: bool
    comments: bool
    summary: bool

    def available_tool_names(self) -> List[str]:
        tools: List[str] = []
        if self.content:
            tools.append("fetch_content")
        if self.comments:
            tools.append("fetch_comments")
        if self.summary:
            tools.append("summarise_article")
            if self.comments:
                tools.append("summarise_comments")
        tools.extend(["compose_markdown", "validate_markdown"])
        return tools


class AgentController:
    """LLM-backed planner that derives tool execution steps for the workflow."""

    def __init__(
        self,
        settings: AppSettings,
        *,
        content_enabled: bool,
        comments_enabled: bool,
        summary_enabled: bool,
    ) -> None:
        self._settings = settings
        self._caps = _PlannerCapabilities(
            content=content_enabled,
            comments=comments_enabled,
            summary=summary_enabled,
        )
        self._client = None
        planner_conf = settings.planner
        credentials = settings.credentials
        network = settings.network

        if (
            planner_conf.enabled
            and not _is_placeholder(credentials.deepseek_api_key)
            and not _is_placeholder(credentials.deepseek_base_url)
            and OpenAI is not None
        ):
            base_url = str(credentials.deepseek_base_url or "").rstrip("/")
            if base_url and not base_url.endswith("/v1"):
                base_url = f"{base_url}/v1"
            try:
                self._client = OpenAI(
                    api_key=str(credentials.deepseek_api_key),
                    base_url=base_url or None,
                    default_headers={"User-Agent": network.user_agent},
                )
            except Exception as exc:  # pragma: no cover - instantiation edge cases
                LOGGER.warning("Failed to initialise planner client: %s", exc)
                self._client = None

    def plan(
        self,
        context: DecisionContext,
        candidates: Sequence[HackerNewsItem],
    ) -> AgentPlan:
        if not candidates:
            return AgentPlan(
                selected_story_ids=[],
                tool_steps=self._build_default_tool_steps([]),
                notes="No candidates available; nothing to execute.",
            )

        if self._client is None:
            return self._build_default_plan(candidates, "Planner disabled or unavailable.")

        try:
            response_text = self._request_plan(context, candidates)
        except PlannerError as exc:
            LOGGER.warning("Planner request failed; falling back to default plan: %s", exc)
            return self._build_default_plan(candidates, str(exc))

        try:
            payload = json.loads(response_text)
        except json.JSONDecodeError as exc:
            LOGGER.warning("Planner returned invalid JSON; using default plan: %s", exc)
            return self._build_default_plan(candidates, "Invalid planner JSON", raw_response=response_text)

        selected_ids = self._parse_selected_ids(payload)
        if not selected_ids:
            return self._build_default_plan(
                candidates,
                "Planner omitted selections; using fallback plan.",
                raw_response=response_text,
            )

        tool_steps = self._parse_tool_steps(payload)
        if not tool_steps:
            tool_steps = self._build_default_tool_steps(selected_ids)

        omitted = self._parse_omitted(payload)
        notes = payload.get("notes")

        return AgentPlan(
            selected_story_ids=selected_ids,
            tool_steps=tool_steps,
            omitted_story_reasons=omitted,
            notes=str(notes) if notes else None,
            raw_response=response_text,
        )

    # ------------------------------------------------------------------
    # LLM handling helpers

    def _request_plan(
        self,
        context: DecisionContext,
        candidates: Sequence[HackerNewsItem],
    ) -> str:
        planner_conf = self._settings.planner
        available_tools = self._caps.available_tool_names()
        candidate_payload = [
            {
                "id": item.id,
                "rank": item.rank,
                "score": item.score,
                "comment_count": item.comment_count,
                "age_minutes": item.age_minutes,
                "title": item.title,
                "url": item.url or item.discussion_url,
                "discussion_url": item.discussion_url,
            }
            for item in candidates
        ]

        context_payload = {
            "goal": context.goal,
            "run_at": context.run_at.isoformat(),
            "length_budget_words": context.length_budget_words,
            "history": context.history,
            "already_covered_ids": context.already_covered_ids,
            "media_budget": context.media_budget,
            "structure_validation": context.structure_validation,
        }
        if context.notes:
            context_payload["operator_notes"] = context.notes

        instructions = {
            "selected_story_ids": "Ordered list of story ids to feature (highest priority first).",
            "tool_plan": (
                "Sequence of tool invocations. Each item must include 'tool', optional 'rationale', "
                "and 'arguments' (object). Only use tools from available_tools."
            ),
            "omitted": "List of {id, reason} explaining skipped stories (optional).",
            "notes": "Optional high-level notes for operators.",
        }

        system_prompt = self._build_system_prompt(available_tools)
        user_payload = {
            "context": context_payload,
            "candidates": candidate_payload,
            "available_tools": available_tools,
            "tool_catalogue": {name: TOOL_CATALOGUE[name] for name in available_tools if name in TOOL_CATALOGUE},
            "instructions": instructions,
        }

        try:
            response = self._client.chat.completions.create(
                model=planner_conf.model,
                temperature=planner_conf.temperature,
                max_tokens=planner_conf.max_tokens,
                timeout=self._settings.network.request_timeout,
                response_format={"type": "json_object"},
                messages=[
                    {
                        "role": "system",
                        "content": system_prompt,
                    },
                    {
                        "role": "user",
                        "content": json.dumps(user_payload, ensure_ascii=False),
                    },
                ],
            )
        except Exception as exc:  # pragma: no cover - network failures
            raise PlannerError(f"Planner request failed: {exc}") from exc

        try:
            content_text = response.choices[0].message.content or ""
        except (AttributeError, IndexError) as exc:  # pragma: no cover - schema changes
            raise PlannerError("Planner response missing content") from exc

        if not content_text.strip():
            raise PlannerError("Planner returned empty content")
        return content_text

    @staticmethod
    def _build_system_prompt(available_tools: Sequence[str]) -> str:
        tools_list = ", ".join(available_tools)
        return (
            "You are the planning controller for the HKNews Daily Digest agent. "
            "Decide which tools to run and in what order to satisfy the run context. "
            "Return ONLY a JSON object matching the requested schema. "
            f"Limit tool usage to this set: [{tools_list}]."
        )

    # ------------------------------------------------------------------
    # Parsing helpers

    def _parse_selected_ids(self, payload: dict) -> List[int]:
        raw_ids = payload.get("selected_story_ids")
        if isinstance(raw_ids, list):
            selected = []
            seen = set()
            for item in raw_ids:
                try:
                    story_id = int(item)
                except (TypeError, ValueError):
                    continue
                if story_id in seen:
                    continue
                selected.append(story_id)
                seen.add(story_id)
            return selected
        return []

    def _parse_tool_steps(self, payload: dict) -> List[AgentToolStep]:
        raw_steps = payload.get("tool_plan")
        if not isinstance(raw_steps, list):
            return []
        available = set(self._caps.available_tool_names())

        steps: List[AgentToolStep] = []
        for entry in raw_steps:
            if not isinstance(entry, dict):
                continue
            tool = str(entry.get("tool") or "").strip()
            if not tool:
                continue
            if not self._settings.planner.allow_unavailable_tools and tool not in available:
                LOGGER.debug("Skipping unavailable tool requested by planner: %s", tool)
                continue
            raw_args = entry.get("arguments")
            arguments = raw_args if isinstance(raw_args, dict) else {}
            rationale = entry.get("rationale")
            steps.append(
                AgentToolStep(
                    tool=tool,
                    arguments={str(k): v for k, v in arguments.items()},
                    rationale=str(rationale) if rationale else None,
                )
            )

        essential = {"compose_markdown", "validate_markdown"}
        present = {step.tool for step in steps}
        missing = essential - present
        if missing:
            steps.extend(
                AgentToolStep(tool=name, rationale="Appended fallback step.") for name in sorted(missing)
            )
        return steps

    @staticmethod
    def _parse_omitted(payload: dict) -> dict[int, str]:
        omitted_raw = payload.get("omitted")
        if not isinstance(omitted_raw, list):
            return {}
        omitted: dict[int, str] = {}
        for entry in omitted_raw:
            if not isinstance(entry, dict):
                continue
            try:
                story_id = int(entry.get("id"))
            except (TypeError, ValueError):
                continue
            reason = entry.get("reason")
            if story_id and reason:
                omitted[story_id] = str(reason)
        return omitted

    # ------------------------------------------------------------------
    # Default/fallback planning utilities

    def _build_default_plan(
        self,
        candidates: Sequence[HackerNewsItem],
        note: str,
        *,
        raw_response: str | None = None,
    ) -> AgentPlan:
        selected = [item.id for item in candidates[: self._settings.agent.max_items]]
        steps = self._build_default_tool_steps(selected)
        return AgentPlan(
            selected_story_ids=selected,
            tool_steps=steps,
            notes=note,
            raw_response=raw_response,
        )

    def _build_default_tool_steps(self, story_ids: Sequence[int]) -> List[AgentToolStep]:
        steps: List[AgentToolStep] = []
        story_ids_list = list(story_ids)
        if self._caps.content and story_ids_list:
            steps.append(
                AgentToolStep(
                    tool="fetch_content",
                    arguments={"story_ids": story_ids_list},
                    rationale="Default: gather article bodies.",
                )
            )
        if self._caps.comments and story_ids_list:
            steps.append(
                AgentToolStep(
                    tool="fetch_comments",
                    arguments={"story_ids": story_ids_list},
                    rationale="Default: sample HN discussions.",
                )
            )
        if self._caps.summary and story_ids_list:
            steps.append(
                AgentToolStep(
                    tool="summarise_article",
                    arguments={"story_ids": story_ids_list},
                    rationale="Default: provide article summaries.",
                )
            )
            if self._caps.comments:
                steps.append(
                    AgentToolStep(
                        tool="summarise_comments",
                        arguments={"story_ids": story_ids_list},
                        rationale="Default: condense discussion highlights.",
                    )
                )
        steps.append(AgentToolStep(tool="compose_markdown", rationale="Default renderer."))
        steps.append(
            AgentToolStep(tool="validate_markdown", rationale="Ensure structure + budgets.")
        )
        return steps
