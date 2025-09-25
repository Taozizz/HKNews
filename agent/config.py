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


class NetworkConfig(BaseModel):
    request_timeout: int = Field(10, ge=1)
    max_retries: int = Field(3, ge=0)
    user_agent: str = Field("HKNews-Agent/0.1", min_length=1)


class OutputConfig(BaseModel):
    reports_dir: Path = Path("reports")
    include_raw_html: bool = False


class SummaryConfig(BaseModel):
    enabled: bool = True
    model: str = Field("deepseek-chat", min_length=1)
    max_tokens: int = Field(600, ge=1)
    temperature: float = Field(0.3, ge=0.0, le=2.0)
    insight_count: int = Field(3, ge=0)


class ReportConfig(BaseModel):
    ai_generated: bool = True
    model: str = Field("deepseek-chat", min_length=1)
    max_tokens: int = Field(2000, ge=1)
    temperature: float = Field(0.3, ge=0.0, le=2.0)


class ContentFilterConfig(BaseModel):
    enabled: bool = True
    model: str = Field("deepseek-chat", min_length=1)
    temperature: float = Field(0.1, ge=0.0, le=2.0)
    min_confidence_threshold: float = Field(0.7, ge=0.0, le=1.0)


class CredentialsConfig(BaseModel):
    deepseek_api_key: Optional[str] = None
    deepseek_base_url: Optional[str] = None


class AppSettings(BaseModel):
    agent: AgentConfig = AgentConfig()
    network: NetworkConfig = NetworkConfig()
    output: OutputConfig = OutputConfig()
    summary: SummaryConfig = SummaryConfig()
    report: ReportConfig = ReportConfig()
    content_filter: ContentFilterConfig = ContentFilterConfig()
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
