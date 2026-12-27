#!/usr/bin/env python3
"""Restore and publish the versioned generated-data snapshot outside main history.

The snapshot branch is deliberately rewritten as a single-root commit. It contains the canonical
app dataset, validated historical CALC archive, live player baseline and checksum manifest.
The legacy main/data/latest.json copy remains a compatibility endpoint during the APK cutover.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT_BRANCH = "generated-data-snapshot"
SNAPSHOT_REF = f"refs/remotes/origin/{SNAPSHOT_BRANCH}"
LEGACY_SNAPSHOT_FILES = (
    "data/speed_history.json",
    "data/live_speed_baseline.json",
)
SNAPSHOT_FILES = (*LEGACY_SNAPSHOT_FILES, "data/latest.json")
MANIFEST_PATH = "manifest.json"
SCHEMA_VERSION = 2


def _run_git(args: list[str], *, cwd: Path | None = None, capture: bool = False) -> bytes:
    result = subprocess.run(
        ["git", *args],
        cwd=ROOT if cwd is None else cwd,
        check=True,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.PIPE,
    )
    return result.stdout if capture else b""


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_inputs(snapshot_dir: Path, *, require_latest: bool = True) -> tuple[dict, dict, dict | None]:
    history_path = snapshot_dir / LEGACY_SNAPSHOT_FILES[0]
    baseline_path = snapshot_dir / LEGACY_SNAPSHOT_FILES[1]
    try:
        history = json.loads(history_path.read_text(encoding="utf-8"))
        baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"generated snapshot contains unreadable JSON: {error}") from error

    latest = None
    if require_latest:
        try:
            latest = json.loads((snapshot_dir / "data/latest.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError(f"generated snapshot contains unreadable data/latest.json: {error}") from error

    if not isinstance(history, dict) or not isinstance(history.get("seasons"), dict):
        raise ValueError("speed_history.json has no seasons object")
    if not isinstance(history.get("season_sources"), dict):
        raise ValueError("speed_history.json has no season_sources object")
    if not isinstance(baseline, dict):
        raise ValueError("live_speed_baseline.json must contain a JSON object")

    season = baseline.get("season")
    generated = baseline.get("generated")
    profiles = baseline.get("profiles")
    normalisation = baseline.get("normalisation")
    tour_rate = baseline.get("tourAceRate")
    if not isinstance(season, int) or season < 1991:
        raise ValueError(f"live baseline has an invalid season: {season!r}")
    if not isinstance(generated, str) or not generated.strip():
        raise ValueError("live baseline is missing its generated timestamp")
    if not isinstance(profiles, list) or len(profiles) < 20:
        raise ValueError("live baseline has fewer than 20 player profiles")
    if (
        not isinstance(normalisation, (int, float))
        or not math.isfinite(float(normalisation))
        or normalisation <= 0
    ):
        raise ValueError("live baseline has an invalid normalisation value")
    if (
        not isinstance(tour_rate, (int, float))
        or not math.isfinite(float(tour_rate))
        or not 0 < tour_rate < 1
    ):
        raise ValueError("live baseline has an invalid tourAceRate")
    if any(not isinstance(item, dict) or not item.get("name") for item in profiles):
        raise ValueError("live baseline contains an unnamed or malformed player profile")

    if latest is not None:
        if (
            not isinstance(latest, dict)
            or not isinstance(latest.get("meta"), dict)
            or not isinstance(latest.get("tournaments"), list)
            or not isinstance(latest.get("readings"), list)
        ):
            raise ValueError("data/latest.json has an invalid dataset structure")
        if latest.get("speedBaseline") != baseline:
            raise ValueError("data/latest.json does not embed the exact live baseline")
        if latest["meta"].get("season") != season:
            raise ValueError("data/latest.json and the live baseline belong to different seasons")
    return history, baseline, latest


def _manifest_snapshot_files(manifest: dict) -> tuple[str, ...]:
    if not isinstance(manifest, dict):
        raise ValueError("generated snapshot manifest must be a JSON object")
    version = manifest.get("schemaVersion")
    files = manifest.get("files")
    if not isinstance(files, dict):
        raise ValueError("generated snapshot manifest has no files map")
    if version == 1 and set(files) == set(LEGACY_SNAPSHOT_FILES):
        return LEGACY_SNAPSHOT_FILES
    if version == SCHEMA_VERSION and set(files) == set(SNAPSHOT_FILES):
        return SNAPSHOT_FILES
    raise ValueError("generated snapshot manifest has an unsupported schema or file set")


def create_manifest(snapshot_dir: Path) -> dict:
    history, baseline, _ = _load_inputs(snapshot_dir)
    files = {}
    for relative_path in SNAPSHOT_FILES:
        path = snapshot_dir / relative_path
        if not path.is_file() or path.stat().st_size == 0:
            raise ValueError(f"required generated snapshot file is missing or empty: {relative_path}")
        files[relative_path] = {
            "bytes": path.stat().st_size,
            "sha256": _file_sha256(path),
        }
    return {
        "schemaVersion": SCHEMA_VERSION,
        "historyGenerated": history.get("generated"),
        "baselineSeason": baseline["season"],
        "baselineGenerated": baseline["generated"],
        "files": files,
    }


def verify_manifest(snapshot_dir: Path, manifest: dict) -> None:
    expected_files = _manifest_snapshot_files(manifest)
    files = manifest["files"]
    for relative_path in expected_files:
        path = snapshot_dir / relative_path
        record = files.get(relative_path)
        if not isinstance(record, dict):
            raise ValueError(f"generated snapshot manifest is missing {relative_path}")
        if not path.is_file():
            raise ValueError(f"generated snapshot file is missing: {relative_path}")
        if path.stat().st_size != record.get("bytes"):
            raise ValueError(f"generated snapshot byte count mismatch: {relative_path}")
        if _file_sha256(path) != record.get("sha256"):
            raise ValueError(f"generated snapshot SHA-256 mismatch: {relative_path}")

    history, baseline, _ = _load_inputs(
        snapshot_dir,
        require_latest="data/latest.json" in expected_files,
    )
    if manifest.get("baselineSeason") != baseline["season"]:
        raise ValueError("generated snapshot manifest baseline season does not match its file")
    if manifest.get("baselineGenerated") != baseline["generated"]:
        raise ValueError("generated snapshot manifest baseline timestamp does not match its file")
    if manifest.get("historyGenerated") != history.get("generated"):
        raise ValueError("generated snapshot manifest history timestamp does not match its file")


def _remote_snapshot_exists() -> bool:
    result = subprocess.run(
        ["git", "ls-remote", "--heads", "origin", f"refs/heads/{SNAPSHOT_BRANCH}"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"could not check the generated-data snapshot branch: {result.stderr.strip()}")
    return bool(result.stdout.strip())


def _fetch_snapshot_branch() -> None:
    _run_git([
        "fetch",
        "--depth=1",
        "origin",
        f"refs/heads/{SNAPSHOT_BRANCH}:{SNAPSHOT_REF}",
    ])


def _write_git_blob(snapshot_dir: Path, ref: str, relative_path: str) -> None:
    content = _run_git(["show", f"{ref}:{relative_path}"], capture=True)
    target = snapshot_dir / relative_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)


def _ensure_commit_available(ref: str) -> None:
    """Fetch a pinned migration seed shallowly when a workflow checkout lacks the object."""
    check = subprocess.run(
        ["git", "cat-file", "-e", f"{ref}^{{commit}}"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if check.returncode == 0:
        return
    _run_git(["fetch", "--no-tags", "--depth=1", "origin", ref])


def restore_snapshot(seed_ref: str | None = None) -> str:
    """Restore a verified snapshot; seed from the pre-migration commit exactly once if needed."""
    with tempfile.TemporaryDirectory(prefix="court-pace-snapshot-restore-") as temporary:
        snapshot_dir = Path(temporary)
        if _remote_snapshot_exists():
            _fetch_snapshot_branch()
            manifest_bytes = _run_git(
                ["show", f"{SNAPSHOT_REF}:{MANIFEST_PATH}"],
                capture=True,
            )
            manifest = json.loads(manifest_bytes.decode("utf-8"))
            snapshot_files = _manifest_snapshot_files(manifest)
            for relative_path in snapshot_files:
                _write_git_blob(snapshot_dir, SNAPSHOT_REF, relative_path)
            verify_manifest(snapshot_dir, manifest)
            source = f"origin/{SNAPSHOT_BRANCH}"
        else:
            if not seed_ref:
                raise RuntimeError(
                    f"origin/{SNAPSHOT_BRANCH} does not exist and no migration seed ref was supplied"
                )
            _ensure_commit_available(seed_ref)
            snapshot_files = SNAPSHOT_FILES
            for relative_path in snapshot_files:
                _write_git_blob(snapshot_dir, seed_ref, relative_path)
            manifest = create_manifest(snapshot_dir)
            verify_manifest(snapshot_dir, manifest)
            source = f"migration seed {seed_ref}"

        for relative_path in snapshot_files:
            destination = ROOT / relative_path
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(snapshot_dir / relative_path, destination)

    print(
        f"Restored generated data from {source}: "
        f"baseline season {manifest['baselineSeason']}, "
        f"history generated {manifest.get('historyGenerated')}"
    )
    return source


def publish_snapshot() -> bool:
    """Publish only the latest validated snapshot as a single-root branch commit."""
    manifest = create_manifest(ROOT)
    verify_manifest(ROOT, manifest)

    if _remote_snapshot_exists():
        _fetch_snapshot_branch()
        try:
            previous = json.loads(
                _run_git(
                    ["show", f"{SNAPSHOT_REF}:{MANIFEST_PATH}"],
                    capture=True,
                ).decode("utf-8")
            )
        except (json.JSONDecodeError, subprocess.CalledProcessError):
            previous = {}
        if previous.get("files") == manifest.get("files"):
            print("Generated snapshot is unchanged; the snapshot branch already has these exact files.")
            return False

    worktree_path = Path(tempfile.mkdtemp(prefix="court-pace-snapshot-worktree-"))
    worktree_path.rmdir()
    try:
        _run_git(["worktree", "add", "--detach", str(worktree_path), "HEAD"])
        branch_name = f"snapshot-publish-{uuid.uuid4().hex}"
        _run_git(["switch", "--orphan", branch_name], cwd=worktree_path)
        _run_git(["rm", "-r", "--force", "--ignore-unmatch", "."], cwd=worktree_path)

        for relative_path in SNAPSHOT_FILES:
            destination = worktree_path / relative_path
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / relative_path, destination)
        (worktree_path / MANIFEST_PATH).write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

        _run_git(
            ["add", "--force", *SNAPSHOT_FILES, MANIFEST_PATH],
            cwd=worktree_path,
        )
        _run_git(["config", "user.name", "court-pace-bot"], cwd=worktree_path)
        _run_git(
            ["config", "user.email", "actions@users.noreply.github.com"],
            cwd=worktree_path,
        )
        _run_git(
            ["commit", "-m", "data: publish validated generated snapshot"],
            cwd=worktree_path,
        )
        _run_git(
            ["push", "--force", "origin", f"HEAD:refs/heads/{SNAPSHOT_BRANCH}"],
            cwd=worktree_path,
        )
    finally:
        subprocess.run(
            ["git", "worktree", "remove", "--force", str(worktree_path)],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        shutil.rmtree(worktree_path, ignore_errors=True)

    print(
        f"Published {SNAPSHOT_BRANCH}: "
        f"history={manifest['files'][SNAPSHOT_FILES[0]]['bytes']} bytes, "
        f"baseline={manifest['files'][SNAPSHOT_FILES[1]]['bytes']} bytes, "
        f"dataset={manifest['files'][SNAPSHOT_FILES[2]]['bytes']} bytes"
    )
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    restore_parser = commands.add_parser("restore", help="restore the latest verified snapshot")
    restore_parser.add_argument(
        "--seed-ref",
        help="one-time migration commit containing the previously tracked data files",
    )
    commands.add_parser("publish", help="publish the current validated files to the snapshot branch")
    args = parser.parse_args()

    try:
        if args.command == "restore":
            restore_snapshot(args.seed_ref)
        else:
            publish_snapshot()
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"generated-data snapshot error: {error}\n")


if __name__ == "__main__":
    main()
