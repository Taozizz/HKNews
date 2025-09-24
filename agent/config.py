"""Configuration loading utilities for the HKNews agent."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable, Optional

from pydantic import BaseModel, Field

try:
    import yaml  # type: ignore
except Exception:  # pragma: no cover - optional dependency
    yaml = None

DEFAULT_CONFIG_PATHS: tuple[Path, ...] = (
    Path("configs/settings.local.yaml"),
    Path("configs/settings.example.yaml"),
)


class AgentConfig(BaseModel):
    max_items: int = Field(5, ge=1)
    min_score: int = Field(150, ge=0)
    enable_comments: bool = True
    length_budget_words: int = Field(1200, ge=200)
    history_window: int = Field(5, ge=0, le=30)


class NetworkConfig(BaseModel):
    request_timeout: int = Field(10, ge=1)
    max_retries: int = Field(3, ge=0)
    user_agent: str = Field("HKNews-Agent/0.1", min_length=1)


class ExternalConfig(BaseModel):
    enabled: bool = True
    max_links: int = Field(2, ge=0, le=5)


class OutputConfig(BaseModel):
    reports_dir: Path = Path("reports")
    include_raw_html: bool = False
    max_media_items: int = Field(2, ge=0, le=10)
    enforce_structure: bool = True
    external: ExternalConfig = ExternalConfig()


class CommentsConfig(BaseModel):
    max_threads: int = Field(3, ge=0, le=10)
    max_depth: int = Field(2, ge=0, le=8)
    min_score: int = Field(5, ge=0, le=200)


class SummaryConfig(BaseModel):
    enabled: bool = True
    model: str = Field("deepseek-chat", min_length=1)
    max_tokens: int = Field(600, ge=1)
    temperature: float = Field(0.3, ge=0.0, le=2.0)
    insight_count: int = Field(3, ge=0)


class PlannerConfig(BaseModel):
    enabled: bool = True
    model: str = Field("deepseek-reasoner", min_length=1)
    max_tokens: int = Field(2048, ge=256)
    temperature: float = Field(0.0, ge=0.0, le=2.0)
    allow_unavailable_tools: bool = False


class CredentialsConfig(BaseModel):
    deepseek_api_key: Optional[str] = None
    deepseek_base_url: Optional[str] = None


class AppSettings(BaseModel):
    agent: AgentConfig = AgentConfig()
    network: NetworkConfig = NetworkConfig()
    output: OutputConfig = OutputConfig()
    comments: CommentsConfig = CommentsConfig()
    summary: SummaryConfig = SummaryConfig()
    planner: PlannerConfig = PlannerConfig()
    credentials: CredentialsConfig = CredentialsConfig()


def load_settings(config_path: Path | None = None) -> AppSettings:
    """Load application settings from YAML/JSON, falling back to defaults when missing."""
    candidates: Iterable[Path]
    if config_path is not None:
        candidates = (config_path,)
    else:
        candidates = DEFAULT_CONFIG_PATHS

    data: dict[str, object] = {}
    for candidate in candidates:
        if candidate.is_file():
            text = candidate.read_text(encoding="utf-8")
            if not text.strip():
                break
            if yaml is not None:
                loaded = yaml.safe_load(text) or {}
            else:
                loaded = json.loads(text)
            if isinstance(loaded, dict):
                data = loaded
            break
    return AppSettings.model_validate(data)
