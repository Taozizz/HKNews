from __future__ import annotations

from agent.cli import main


def test_cli_dry_run_creates_output_dir(tmp_path):
    target_dir = tmp_path / "reports"
    exit_code = main(["run", "--dry-run", "--output", str(target_dir)])
    assert exit_code == 0
    assert target_dir.exists()
    assert not list(target_dir.iterdir())


def test_cli_generates_report(tmp_path):
    target_dir = tmp_path / "reports"
    exit_code = main(["run", "--output", str(target_dir)])
    assert exit_code == 0
    reports = list(target_dir.glob("*-hn-digest.md"))
    assert len(reports) == 1
    content = reports[0].read_text(encoding="utf-8")
    assert "HKNews Digest" in content
