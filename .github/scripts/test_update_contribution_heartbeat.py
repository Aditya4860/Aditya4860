"""Unit tests for update_contribution_heartbeat.py."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from update_contribution_heartbeat import (  # noqa: E402
    load_heartbeat,
    update_heartbeat,
    write_github_outputs,
)


class TestUpdateContributionHeartbeat(unittest.TestCase):
    """Verify heartbeat update rules across triggers and edge cases."""

    def test_schedule_records_once_per_utc_day(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            hb_path = Path(tmpdir) / "contribution-heartbeat.json"
            day1_morning = datetime(2026, 12, 15, 1, 15, 0, tzinfo=timezone.utc)
            day1_evening = datetime(2026, 12, 15, 13, 15, 0, tzinfo=timezone.utc)
            day2_morning = datetime(2026, 12, 16, 1, 15, 0, tzinfo=timezone.utc)

            should_commit, commit_date, state = update_heartbeat(
                hb_path, "schedule", "101", now_utc=day1_morning
            )
            self.assertTrue(should_commit)
            self.assertEqual(commit_date, "2026-12-15")
            self.assertEqual(state["totalAutomatedCommits"], 1)
            self.assertEqual(state["lastTrigger"], "schedule")
            self.assertEqual(state["lastRunId"], "101")

            # Second scheduled run on the same UTC date should not duplicate commit.
            should_commit, commit_date, state = update_heartbeat(
                hb_path, "schedule", "102", now_utc=day1_evening
            )
            self.assertFalse(should_commit)
            self.assertEqual(commit_date, "2026-12-15")
            self.assertEqual(state["totalAutomatedCommits"], 1)
            self.assertEqual(state["lastRunId"], "101")

            # Next UTC day should record a new commit.
            should_commit, commit_date, state = update_heartbeat(
                hb_path, "schedule", "103", now_utc=day2_morning
            )
            self.assertTrue(should_commit)
            self.assertEqual(commit_date, "2026-12-16")
            self.assertEqual(state["totalAutomatedCommits"], 2)
            self.assertEqual(state["lastRunId"], "103")

    def test_workflow_dispatch_always_records_and_push_skips(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            hb_path = Path(tmpdir) / "contribution-heartbeat.json"
            ts = datetime(2026, 12, 15, 10, 0, 0, tzinfo=timezone.utc)

            should_commit, _, state = update_heartbeat(
                hb_path, "schedule", "201", now_utc=ts
            )
            self.assertTrue(should_commit)
            self.assertEqual(state["totalAutomatedCommits"], 1)

            # Manual dispatch on same day should still commit.
            should_commit, _, state = update_heartbeat(
                hb_path, "workflow_dispatch", "202", now_utc=ts
            )
            self.assertTrue(should_commit)
            self.assertEqual(state["totalAutomatedCommits"], 2)
            self.assertEqual(state["lastTrigger"], "workflow_dispatch")

            # Push trigger should never auto-commit.
            should_commit, _, state = update_heartbeat(
                hb_path, "push", "203", now_utc=ts
            )
            self.assertFalse(should_commit)
            self.assertEqual(state["totalAutomatedCommits"], 2)

    def test_corrupt_json_recovers_gracefully(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            hb_path = Path(tmpdir) / "contribution-heartbeat.json"
            hb_path.write_text("{not valid json", encoding="utf-8")

            loaded = load_heartbeat(hb_path)
            self.assertEqual(loaded["totalAutomatedCommits"], 0)
            self.assertEqual(loaded["lastCommitDate"], "")

            should_commit, _, state = update_heartbeat(
                hb_path,
                "schedule",
                "301",
                now_utc=datetime(2026, 12, 15, 1, 15, 0, tzinfo=timezone.utc),
            )
            self.assertTrue(should_commit)
            self.assertEqual(state["totalAutomatedCommits"], 1)
            parsed = json.loads(hb_path.read_text(encoding="utf-8"))
            self.assertEqual(parsed["totalAutomatedCommits"], 1)

    def test_write_github_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            out_path = Path(tmpdir) / "github_output.txt"
            write_github_outputs(out_path, True, "2026-12-15")
            content = out_path.read_text(encoding="utf-8")
            self.assertEqual(content, "should_commit=true\ncommit_date=2026-12-15\n")


if __name__ == "__main__":
    unittest.main()
