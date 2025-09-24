from __future__ import annotations

import json

from agent.cli import main


def test_cli_dry_run_produces_plan(tmp_path):
    target_dir = tmp_path / "reports"
    exit_code = main(["run", "--dry-run", "--output", str(target_dir)])
    assert exit_code == 0
    plan_files = list(target_dir.glob("*-dry-run-preview.json"))
    assert plan_files, "Expected a dry run preview manifest"
    payload = json.loads(plan_files[0].read_text(encoding="utf-8"))

    assert payload["context"]["goal"].startswith("Generate today's Hacker News digest")
    assert payload["output_constraints"]["filename_template"] == "{timestamp}-hn-digest.md"
    assert payload["context"]["media_budget"] >= 0
    assert payload["context"]["structure_validation"] is True
    assert payload["output_constraints"]["max_media_items"] >= 0
    tool_names = [tool["name"] for tool in payload["planned_tools"]]
    assert tool_names[0] == "fetch_hacker_news"
    assert "fetch_comments" in tool_names
    assert tool_names[-1] == "validate_markdown"
    assert "compose_markdown" in tool_names
    assert "system" in payload["prompt"] and "user" in payload["prompt"]


def test_cli_generates_report_with_front_matter(tmp_path):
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
    lines = reports[0].read_text(encoding="utf-8").splitlines()

    assert lines[0] == "---"
    front_lines: list[str] = []
    for line in lines[1:]:
        if line == "---":
            break
        front_lines.append(line)
    front_matter = {
        entry.split(":", 1)[0]: entry.split(":", 1)[1].strip() for entry in front_lines
    }
    tools_used = json.loads(front_matter["tools_used"])
    assert "fetch_hacker_news" in tools_used
    assert "fetch_comments" in tools_used
    assert "summarise_article" in tools_used
    assert "summarise_comments" in tools_used
    assert "validate_markdown" in tools_used
    validation = json.loads(front_matter["validation"])
    assert validation["structure_ok"] is True
    assert validation["within_budget"] is True
    assert validation["rolled_back"] is False
    assert json.loads(front_matter["media_budget"]) >= 0
    assert json.loads(front_matter["media_used"]) == 0

    closing_index = lines.index("---", 1)
    body_start = closing_index + 2
    body = "\n".join(lines[body_start:])
    assert "HKNews Daily Digest" in body
    assert "Testing Autonomous Agent Pipelines" in body
    assert "Stub summary for testing purposes." in body
    assert "Key insights:" in body
    assert "Discussion heat:" in body


def test_cli_includes_content_metadata_when_enabled(tmp_path):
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
    lines = reports[0].read_text(encoding="utf-8").splitlines()

    front_lines = []
    for line in lines[1:]:
        if line == "---":
            break
        front_lines.append(line)
    front_matter = {
        entry.split(":", 1)[0]: entry.split(":", 1)[1].strip() for entry in front_lines
    }
    tools_used = json.loads(front_matter["tools_used"])
    assert "fetch_content" in tools_used
    assert "fetch_comments" in tools_used
    assert "fetch_reference" in tools_used
    assert "summarise_comments" in tools_used
    assert json.loads(front_matter["media_used"]) > 0

    closing_index = lines.index("---", 1)
    body_start = closing_index + 2
    content = "\n".join(lines[body_start:])
    assert "Content metadata:" in content
    assert "Article snapshot:" in content
    assert "Short summary of the fetched content." in content
    assert "Media highlights:" in content
    assert "Reference dives:" in content
    assert "Discussion heat:" in content
    assert "Notable viewpoints:" in content
    assert "takeaway" in content
    assert "Tags:" in content

    decision_log = target_dir / "decision-log.jsonl"
    assert decision_log.exists()
    log_lines = decision_log.read_text(encoding="utf-8").strip().splitlines()
    assert log_lines
    record = json.loads(log_lines[-1])
    assert record["story_id"] == 123456
    assert record["included"] is True
