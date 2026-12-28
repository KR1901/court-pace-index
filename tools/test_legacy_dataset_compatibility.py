"""Tests for the pinned legacy dataset compatibility window."""

import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_legacy_dataset_compatibility import evaluate_compatibility_state


CONFIG = {
    "migration_release": "v4.2.21",
    "migration_published_at": "2026-12-27T15:00:40Z",
    "compatibility_window_days": 30,
    "compatibility_expires_at": "2027-01-26T15:00:40Z",
}


def timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class LegacyDatasetCompatibilityTests(unittest.TestCase):
    def test_tracked_legacy_file_is_required_before_expiry(self):
        valid, message = evaluate_compatibility_state(
            timestamp("2027-01-26T15:00:39Z"),
            True,
            CONFIG,
        )

        self.assertTrue(valid, message)
        self.assertIn("Compatibility is active", message)

    def test_untracked_legacy_file_is_rejected_before_expiry(self):
        valid, message = evaluate_compatibility_state(
            timestamp("2027-01-26T15:00:39Z"),
            False,
            CONFIG,
        )

        self.assertFalse(valid)
        self.assertIn("removed before", message)

    def test_tracked_legacy_file_is_rejected_at_exact_expiry(self):
        valid, message = evaluate_compatibility_state(
            timestamp("2027-01-26T15:00:40Z"),
            True,
            CONFIG,
        )

        self.assertFalse(valid)
        self.assertIn("Compatibility expired", message)

    def test_untracked_legacy_file_is_accepted_at_exact_expiry(self):
        valid, message = evaluate_compatibility_state(
            timestamp("2027-01-26T15:00:40Z"),
            False,
            CONFIG,
        )

        self.assertTrue(valid, message)
        self.assertIn("no longer tracked", message)

    def test_untracked_legacy_file_is_accepted_after_expiry(self):
        valid, message = evaluate_compatibility_state(
            timestamp("2027-01-27T00:00:00Z"),
            False,
            CONFIG,
        )

        self.assertTrue(valid, message)

    def test_expiry_must_equal_publication_time_plus_thirty_days(self):
        invalid_config = {**CONFIG, "compatibility_expires_at": "2027-01-27T15:00:40Z"}
        valid, message = evaluate_compatibility_state(
            timestamp("2027-01-01T00:00:00Z"),
            True,
            invalid_config,
        )

        self.assertFalse(valid)
        self.assertIn("does not match", message)

    def test_timestamps_must_include_timezone_information(self):
        invalid_config = {**CONFIG, "migration_published_at": "2026-12-27T15:00:40"}
        valid, message = evaluate_compatibility_state(
            timestamp("2027-01-01T00:00:00Z"),
            True,
            invalid_config,
        )

        self.assertFalse(valid)
        self.assertIn("UTC offset", message)

    def test_current_time_must_be_timezone_aware(self):
        valid, message = evaluate_compatibility_state(
            datetime(2027, 1, 1, 0, 0, 0),
            True,
            CONFIG,
        )

        self.assertFalse(valid)
        self.assertIn("timezone-aware", message)

    def test_migration_release_tag_must_be_present(self):
        invalid_config = {**CONFIG, "migration_release": ""}
        valid, message = evaluate_compatibility_state(
            timestamp("2027-01-01T00:00:00Z"),
            True,
            invalid_config,
        )

        self.assertFalse(valid)
        self.assertIn("release tag", message)


if __name__ == "__main__":
    unittest.main()
