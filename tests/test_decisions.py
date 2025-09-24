from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from agent.decisions import parse_decision_line, read_decision_log


def test_parse_decision_line_roundtrip():
    now = datetime.now(tz=timezone.utc).isoformat()
    payload = json.dumps(
        {
            "story_id": 123,
            "title": "Sample",
            "included": True,
            "reason": "selected",
            "score": 250,
            "comment_heat": 512.5,
            "references": 2,
            "timestamp": now,
        }
    )
    entry = parse_decision_line(payload)
    assert entry.story_id == 123
    assert entry.title == "Sample"
    assert entry.included is True
    assert entry.comment_heat == 512.5
    assert entry.references == 2


def test_read_decision_log(tmp_path: Path):
    log_path = tmp_path / "decision-log.jsonl"
    log_path.write_text(
        '\n'.join(
            [
                '{"story_id":1,"title":"A","included":true,"reason":"selected","score":100,"comment_heat":12.5,"references":1,"timestamp":"2024-03-01T00:00:00"}',
                '{"story_id":2,"title":"B","included":false,"reason":"skipped","score":80,"comment_heat":0.0,"references":0,"timestamp":"2024-03-01T01:00:00"}',
            ]
        ),
        encoding="utf-8",
    )

    entries = read_decision_log(log_path)
    assert len(entries) == 2
    assert entries[0].title == "A"
    assert entries[1].included is False
