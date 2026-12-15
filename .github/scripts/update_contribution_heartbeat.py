"""Update the repository contribution heartbeat metadata for scheduled commits."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def load_heartbeat(path: Path) -> dict[str, Any]:
    """Load existing heartbeat metadata or return initialized defaults."""
    defaults: dict[str, Any] = {
        "lastCommitDate": "",
        "lastUpdatedUtc": "",
        "lastTrigger": "init",
        "lastRunId": "",
        "totalAutomatedCommits": 0,
    }
    if not path.exists():
        return defaults

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return defaults

    if not isinstance(raw, dict):
        return defaults

    merged = dict(defaults)
    merged.update(raw)
    try:
        merged["totalAutomatedCommits"] = int(merged.get("totalAutomatedCommits", 0) or 0)
    except (TypeError, ValueError):
        merged["totalAutomatedCommits"] = 0
    return merged


def should_record_commit(event_name: str, last_commit_date: str, today_utc: str) -> bool:
    """Return True when the workflow should create a new commit on main."""
    if event_name == "push":
        return False
    if event_name == "schedule" and last_commit_date == today_utc:
        return False
    return True


def update_heartbeat(
    path: Path,
    event_name: str,
    run_id: str,
    now_utc: datetime | None = None,
) -> tuple[bool, str, dict[str, Any]]:
    """Update heartbeat JSON when a commit should be recorded.

    Returns (should_commit, commit_date, updated_state).
    """
    current_time = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    today_utc = current_time.strftime("%Y-%m-%d")
    timestamp_utc = current_time.strftime("%Y-%m-%dT%H:%M:%SZ")

    state = load_heartbeat(path)
    last_date = str(state.get("lastCommitDate", "") or "")
    commit_needed = should_record_commit(event_name, last_date, today_utc)

    if not commit_needed:
        return False, today_utc, state

    updated = {
        "lastCommitDate": today_utc,
        "lastUpdatedUtc": timestamp_utc,
        "lastTrigger": event_name,
        "lastRunId": str(run_id),
        "totalAutomatedCommits": int(state.get("totalAutomatedCommits", 0)) + 1,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(updated, indent=2) + "\n", encoding="utf-8")
    return True, today_utc, updated


def write_github_outputs(output_path: Path, should_commit: bool, commit_date: str) -> None:
    """Append step outputs in GitHub Actions format."""
    lines = [
        f"should_commit={'true' if should_commit else 'false'}\n",
        f"commit_date={commit_date}\n",
    ]
    with output_path.open("a", encoding="utf-8") as handle:
        handle.writelines(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Update contribution heartbeat JSON.")
    parser.add_argument(
        "--path",
        type=Path,
        default=Path(".github/contribution-heartbeat.json"),
        help="Path to the contribution heartbeat JSON file.",
    )
    parser.add_argument("--event", required=True, help="GitHub Actions event name.")
    parser.add_argument("--run-id", default="", help="GitHub Actions run ID.")
    parser.add_argument(
        "--github-output",
        type=Path,
        default=None,
        help="Optional GITHUB_OUTPUT file path.",
    )
    args = parser.parse_args()

    should_commit, commit_date, state = update_heartbeat(
        path=args.path,
        event_name=args.event,
        run_id=args.run_id,
    )

    if args.github_output is not None:
        write_github_outputs(args.github_output, should_commit, commit_date)

    if should_commit:
        print(
            f"Recorded contribution heartbeat for {commit_date} "
            f"(total={state['totalAutomatedCommits']}, trigger={args.event})."
        )
    else:
        print(
            f"Skipping duplicate contribution commit for {commit_date} "
            f"(trigger={args.event})."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
