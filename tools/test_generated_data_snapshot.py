import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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
        latest = {
            "meta": {"season": 2026, "generated": "2026-12-27T05:00:00Z"},
            "tournaments": [],
            "readings": [],
            "speedBaseline": baseline,
        }
        for relative_path, payload in (
            (generated_data_snapshot.SNAPSHOT_FILES[0], history),
            (generated_data_snapshot.SNAPSHOT_FILES[1], baseline),
            (generated_data_snapshot.SNAPSHOT_FILES[2], latest),
        ):
            path = root / relative_path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(payload), encoding="utf-8")


    @staticmethod
    def run_git(repository: Path, *args: str) -> str:
        result = subprocess.run(
            ["git", *args],
            cwd=repository,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        return result.stdout.strip()

    def test_publish_creates_a_single_root_snapshot_and_restore_recovers_it(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "repo"
            remote = Path(temporary) / "remote.git"
            root.mkdir()
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            self.run_git(root, "config", "user.name", "Snapshot Test")
            self.run_git(root, "config", "user.email", "snapshot-test@example.invalid")
            (root / "README.md").write_text("fixture\\n", encoding="utf-8")
            self.run_git(root, "add", "README.md")
            self.run_git(root, "commit", "-m", "fixture base")
            subprocess.run(["git", "init", "--bare", "-q", str(remote)], check=True)
            self.run_git(root, "remote", "add", "origin", str(remote))
            self.make_snapshot(root)

            with patch.object(generated_data_snapshot, "ROOT", root):
                self.assertTrue(generated_data_snapshot.publish_snapshot())

                tip = self.run_git(
                    root,
                    "--git-dir",
                    str(remote),
                    "rev-parse",
                    "refs/heads/generated-data-snapshot",
                )
                parents = self.run_git(
                    root,
                    "--git-dir",
                    str(remote),
                    "rev-list",
                    "--parents",
                    "-n",
                    "1",
                    tip,
                ).split()
                self.assertEqual(1, len(parents), "snapshot tip must have no parent history")

                tracked = self.run_git(
                    root,
                    "--git-dir",
                    str(remote),
                    "ls-tree",
                    "-r",
                    "--name-only",
                    "refs/heads/generated-data-snapshot",
                ).splitlines()
                self.assertEqual(
                    sorted([*generated_data_snapshot.SNAPSHOT_FILES, generated_data_snapshot.MANIFEST_PATH]),
                    sorted(tracked),
                )

                for relative_path in generated_data_snapshot.SNAPSHOT_FILES:
                    (root / relative_path).unlink()
                generated_data_snapshot.restore_snapshot()

                for relative_path in generated_data_snapshot.SNAPSHOT_FILES:
                    self.assertTrue((root / relative_path).is_file())
                self.assertFalse(generated_data_snapshot.publish_snapshot(), "unchanged snapshots must not create commits")

    def test_manifest_verifies_exact_snapshot_files_and_metadata(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.make_snapshot(root)

            manifest = generated_data_snapshot.create_manifest(root)

            generated_data_snapshot.verify_manifest(root, manifest)
            self.assertEqual(2, manifest["schemaVersion"])
            self.assertEqual(2026, manifest["baselineSeason"])
            self.assertEqual(set(generated_data_snapshot.SNAPSHOT_FILES), set(manifest["files"]))

    def test_manifest_accepts_legacy_schema_v1_during_migration(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.make_snapshot(root)
            history, baseline, _ = generated_data_snapshot._load_inputs(root, require_latest=False)
            files = {}
            for relative_path in generated_data_snapshot.LEGACY_SNAPSHOT_FILES:
                path = root / relative_path
                files[relative_path] = {
                    "bytes": path.stat().st_size,
                    "sha256": generated_data_snapshot._file_sha256(path),
                }
            legacy_manifest = {
                "schemaVersion": 1,
                "historyGenerated": history.get("generated"),
                "baselineSeason": baseline["season"],
                "baselineGenerated": baseline["generated"],
                "files": files,
            }

            generated_data_snapshot.verify_manifest(root, legacy_manifest)
            self.assertEqual(
                generated_data_snapshot.LEGACY_SNAPSHOT_FILES,
                generated_data_snapshot._manifest_snapshot_files(legacy_manifest),
            )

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
