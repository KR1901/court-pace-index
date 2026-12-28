#!/usr/bin/env python3
"""Enforce the pinned legacy data/latest.json compatibility window."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "legacy_dataset_compatibility.json"
TRACKED_PATH = "data/latest.json"


def parse_timestamp(value: Any, field: str) -> datetime:
    """Parse an ISO-8601 timestamp and normalize it to UTC."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"compatibility configuration field {field!r} must be a timestamp")
    normalized = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as error:
        raise ValueError(f"compatibility configuration field {field!r} is invalid") from error
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"compatibility configuration field {field!r} must include a UTC offset")
    return parsed.astimezone(timezone.utc)


def evaluate_compatibility_state(
    now: datetime,
    is_tracked: bool,
    config: dict[str, Any],
) -> tuple[bool, str]:
    """Return whether the tracked-file state matches the configured window."""
    if now.tzinfo is None or now.utcoffset() is None:
        return False, "The current time must be timezone-aware."
    now_utc = now.astimezone(timezone.utc)

    migration_release = config.get("migration_release")
    if not isinstance(migration_release, str) or not migration_release.strip():
        return False, "The migration release tag must be a non-empty string."

    window_days = config.get("compatibility_window_days")
    if not isinstance(window_days, int) or isinstance(window_days, bool) or window_days <= 0:
        return False, "The compatibility window length must be a positive whole number of days."

    try:
        published_at = parse_timestamp(config.get("migration_published_at"), "migration_published_at")
        expires_at = parse_timestamp(config.get("compatibility_expires_at"), "compatibility_expires_at")
    except ValueError as error:
        return False, str(error)

    expected_expiry = published_at + timedelta(days=window_days)
    if expires_at != expected_expiry:
        return False, (
            "The configured expiry does not match the migration publication timestamp "
            f"plus {window_days} days (expected {expected_expiry.isoformat()})."
        )

    if now_utc < expires_at:
        if not is_tracked:
            return False, (
                f"{TRACKED_PATH} was removed before the compatibility window expired at "
                f"{expires_at.isoformat()}; restore the legacy mirror until then."
            )
        return True, (
            f"Compatibility is active until {expires_at.isoformat()}; "
            f"{TRACKED_PATH} is still tracked."
        )

    if is_tracked:
        return False, (
            f"Compatibility expired at {expires_at.isoformat()}, but {TRACKED_PATH} is still tracked. "
            "Open the separate legacy-mirror retirement PR and remove the main-branch copy."
        )
    return True, (
        f"Compatibility expired at {expires_at.isoformat()} and "
        f"{TRACKED_PATH} is no longer tracked."
    )


def is_tracked(path: str = TRACKED_PATH) -> bool:
    """Check the Git index, not the working-tree file's mere presence."""
    result = subprocess.run(
        ["git", "ls-files", "--error-unmatch", "--", path],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode == 0:
        return path in result.stdout.splitlines()
    if result.returncode == 1 and not result.stdout.strip():
        return False
    detail = result.stderr.strip() or result.stdout.strip() or f"exit code {result.returncode}"
    raise RuntimeError(f"Could not determine whether {path} is tracked: {detail}")


def main() -> int:
    try:
        config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        if not isinstance(config, dict):
            raise ValueError("compatibility configuration must be a JSON object")
        valid, message = evaluate_compatibility_state(
            datetime.now(timezone.utc),
            is_tracked(),
            config,
        )
    except (OSError, json.JSONDecodeError, RuntimeError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    print(("PASS: " if valid else "ERROR: ") + message)
    return 0 if valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
