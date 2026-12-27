import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generated_data_snapshot  # noqa: E402


class GeneratedDataSnapshotTests(unittest.TestCase):
    def make_snapshot(self, root: Path) -> None:
        history = {
            "generated": "2026-12-27",
            "season_sources": {"2026": "TennisMyLife ATP Match Database"},
            "seasons": {"2026": {"paris": {"speed": 1.0, "matches": 10}}},
        }
        baseline = {
            "season": 2026,
            "generated": "2026-12-27T05:00:00Z",
            "normalisation": 1.0,
            "tourAceRate": 0.05,
            "profiles": [
                {"name": f"Player {index}", "serveRate": 0.05, "concedeRate": 0.05}
                for index in range(20)
            ],
        }
        for relative_path, payload in (
            (generated_data_snapshot.SNAPSHOT_FILES[0], history),
            (generated_data_snapshot.SNAPSHOT_FILES[1], baseline),
        ):
            path = root / relative_path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(payload), encoding="utf-8")

    def test_manifest_verifies_exact_snapshot_files_and_metadata(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.make_snapshot(root)

            manifest = generated_data_snapshot.create_manifest(root)

            generated_data_snapshot.verify_manifest(root, manifest)
            self.assertEqual(1, manifest["schemaVersion"])
            self.assertEqual(2026, manifest["baselineSeason"])
            self.assertEqual(set(generated_data_snapshot.SNAPSHOT_FILES), set(manifest["files"]))

    def test_manifest_rejects_modified_file_bytes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.make_snapshot(root)
            manifest = generated_data_snapshot.create_manifest(root)
            target = root / generated_data_snapshot.SNAPSHOT_FILES[0]
            target.write_text(target.read_text(encoding="utf-8") + "\n", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "byte count mismatch|SHA-256 mismatch"):
                generated_data_snapshot.verify_manifest(root, manifest)

    def test_manifest_rejects_missing_file(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.make_snapshot(root)
            manifest = generated_data_snapshot.create_manifest(root)
            (root / generated_data_snapshot.SNAPSHOT_FILES[1]).unlink()

            with self.assertRaisesRegex(ValueError, "file is missing"):
                generated_data_snapshot.verify_manifest(root, manifest)

    def test_invalid_or_too_small_live_baseline_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.make_snapshot(root)
            baseline_path = root / generated_data_snapshot.SNAPSHOT_FILES[1]
            baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
            baseline["profiles"] = baseline["profiles"][:19]
            baseline_path.write_text(json.dumps(baseline), encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "fewer than 20"):
                generated_data_snapshot.create_manifest(root)

    def test_manifest_rejects_a_mismatched_baseline_generation(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.make_snapshot(root)
            manifest = generated_data_snapshot.create_manifest(root)
            manifest["baselineGenerated"] = "stale"

            with self.assertRaisesRegex(ValueError, "timestamp does not match"):
                generated_data_snapshot.verify_manifest(root, manifest)


if __name__ == "__main__":
    unittest.main()
