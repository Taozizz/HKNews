from __future__ import annotations

import json

from agent.cli import main


def test_cli_dry_run_creates_output_dir(tmp_path):
    target_dir = tmp_path / "reports"
    exit_code = main(["run", "--dry-run", "--output", str(target_dir)])
    assert exit_code == 0
    assert target_dir.exists()
    assert not list(target_dir.iterdir())


def test_cli_generates_report(tmp_path):
    config_path = tmp_path / "settings.json"
    config_path.write_text(
        json.dumps(
            {
                "agent": {"max_items": 1, "min_score": 0},
                "summary": {"enabled": True},
                "credentials": {
                    "deepseek_api_key": "test-key",
                    "deepseek_base_url": "https://api.example.com",
                },
            }
        ),
        encoding="utf-8",
    )

    target_dir = tmp_path / "reports"
    exit_code = main([
        "run",
        "--output",
        str(target_dir),
        "--config",
        str(config_path),
    ])
    assert exit_code == 0
    reports = list(target_dir.glob("*-hn-digest.md"))
    assert len(reports) == 1
    content = reports[0].read_text(encoding="utf-8")
    assert "HKNews Digest" in content
    assert "## Overview" in content
    assert "Testing Autonomous Agent Pipelines" in content
    assert "Comments: 48" in content
    assert "### Summary" in content
    assert "Stub summary for testing purposes." in content
    assert "Key insight A" in content


def test_cli_includes_content_preview(tmp_path):
    config_path = tmp_path / "settings.json"
    config_path.write_text(
        json.dumps(
            {
                "agent": {"max_items": 1, "min_score": 0},
                "output": {"include_raw_html": True},
                "summary": {"enabled": True},
                "credentials": {
                    "deepseek_api_key": "test-key",
                    "deepseek_base_url": "https://api.example.com",
                },
            }
        ),
        encoding="utf-8",
    )

    target_dir = tmp_path / "reports"
    exit_code = main([
        "run",
        "--output",
        str(target_dir),
        "--config",
        str(config_path),
    ])
    assert exit_code == 0
    reports = list(target_dir.glob("*-hn-digest.md"))
    assert len(reports) == 1
    content = reports[0].read_text(encoding="utf-8")
    assert "### Content Preview" in content
    assert "```text" in content
    assert "Content preview extracted for testing." in content
