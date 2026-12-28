# GitHub Actions maintenance policy

**Reviewed: 28 December 2026**

## Workflow execution limits

Long-running workflow jobs retain a timeout of at least 120 minutes. Lightweight guard jobs may use a shorter, explicitly documented timeout; a timeout is a maximum execution boundary, not a target runtime:

| Workflow | Job timeout |
|---|---:|
| Android CI | 120 minutes |
| Refresh dataset | 120 minutes |
| Refresh live snapshot | 120 minutes |
| Refresh Player Stats | 120 minutes |
| Release | 120 minutes |
| Legacy dataset compatibility guard | 120 minutes |
| ACE probability calibration | 120 minutes |
| Calculation research audit | 180 minutes |
| Deep calculation audit | 120 minutes |
| Event population audit | 180 minutes |
| Lower-tier profile backfill | 210 minutes |
| Next Gen sensitivity study | 120 minutes |
| Speed variant analysis | 120 minutes |
| Surface-specific lower-tier backfill | 180 minutes |

A timeout is a maximum execution boundary, not a target runtime. Existing workflow schedules, concurrency rules, artifact retention, release hand-offs and job names are preserved.

## Action pinning and dependency updates

All third-party actions are pinned to immutable full commit SHAs. The inline version comments identify the reviewed upstream release. Dependabot checks GitHub Actions weekly and groups compatible updates into one maintenance PR.

| Action | Pinned release |
|---|---|
| `actions/checkout` | v7.0.1 |
| `actions/setup-python` | v7.1.0 |
| `actions/setup-java` | v6.3.0 |
| `actions/cache` | v6.1.0 |
| `actions/upload-artifact` | v7.0.2 |
| `actions/github-script` | v9.0.0 |
| `gradle/actions/setup-gradle` | v6.5.0 |
| `softprops/action-gh-release` | v3.1.0 |

Review Dependabot changes before merging, including action inputs, Node runtime requirements, artifact behaviour and permissions.

## Permissions

Existing `actions: write` permissions are intentionally retained where already configured because repository automation uses the Actions API for artifact maintenance. Workflow permissions are otherwise preserved; this policy does not add broad write permissions to workflows that did not already require them.

## Trigger hygiene

Push-triggered build and refresh workflows use `main` as the production branch. Research workflows retain manual dispatch and schedules; their pull-request triggers target `main` rather than the historical merged development branch. The distinct PR/path filters remain in place so expensive audits run only for relevant changes. The Player Stats refresh does not self-trigger from edits to its workflow file; its build still runs for changes to the Player Stats builder, tests or source overrides, and on its existing weekly schedule or manual dispatch.

## Test layout

Kotlin tests live under `app/src/test/java/ink/courtpace/index/**` and run with `./gradlew :app:testDebugUnitTest`.

Python tests are colocated with the tool they cover in `tools/` and are named `test_<tool>.py`. Discover them with `python3 -m unittest discover -s tools -p 'test_*.py'`.

The layouts differ because the Python tools are standalone scripts exercised by CI jobs that do not involve Gradle. A new Python tool must have its test in the same `tools/` directory, named `test_<name>.py`.

## Branch retirement

The repository-native `delete_branch_on_merge` setting is currently disabled. The checked-in `.github/workflows/branch-retirement.yml` supplies guarded automation for eligible same-repository merged PR head branches. It skips protected branches, fork-owned branches and any branch referenced by an open PR.

The initial retirement allowlist contains the 17 stale refs recorded in `docs/BRANCH_RETIREMENT_AUDIT.md`. Each candidate is re-fetched and is deleted only when its exact current tip is an ancestor of current `main`, with a final SHA and open-PR check immediately before deletion. The squash-merged `chore/cleanup` branch is handled separately by validating the exact merged PR #54 and matching head SHA. No other historical or unique-work branches are targeted.

The release asset name, signing secret names, job name and calculation implementation are unchanged. Production releases are handed off after successful push-triggered production data refreshes. When both `Refresh dataset` and `Refresh Player Stats` are triggered by the same main-branch push, the release job waits for the sibling run with the same head SHA to succeed before packaging. The release also verifies the bundled Player Stats Davis Cup ledger and matching published asset. Manual dispatch remains available for an explicit recovery run, and the same asset verification applies.


## Generated data snapshot retention

The generated datasets and calculation inputs are stored on the dedicated \`generated-data-snapshot\` branch as a single-root snapshot, not as a growing sequence of commits. The publishing helper replaces the branch only after the existing validation gates pass. Schema v2 contains \`data/latest.json\`, \`data/speed_history.json\`, \`data/live_speed_baseline.json\` and a \`manifest.json\` with byte counts, SHA-256 hashes, season and generation metadata. Restore accepts the former schema-v1 two-file snapshot during migration and verifies every file described by the manifest before placing it in the working tree.

| Data file | Storage policy | Runtime/build contract |
|---|---|---|
| \`data/latest.json\` | Snapshot branch; temporarily dual-published on \`main\` through 2027-01-26T15:00:40Z | v4.2.21 and later use the snapshot raw URL first; the old \`main\` raw URL is the pinned 30-day compatibility mirror; Gradle verifies the snapshot manifest after the local copy is retired |
| \`data/speed_history.json\` | \`generated-data-snapshot\` branch only | Restored for calculation rebuilds, dataset assembly and research tools |
| \`data/live_speed_baseline.json\` | \`generated-data-snapshot\` branch only | Restored with the matching history; embedded byte-for-byte as \`speedBaseline\` in \`data/latest.json\` |
| \`app/src/main/assets/player_stats.json\` | Tracked and bundled in the APK | Independently built and validated by the Player Stats workflow; not moved by this policy |
| \`data/atp_event_periods.json\` | Tracked on \`main\` | Versioned calculation input and chronology audit registry |
| \`data/tennis_abstract_history.json\` | Tracked on \`main\` | Source reference input used by the dataset builder |

\`tools/generated_data_snapshot.py\` is the only supported restore/publish path. \`refresh-data.yml\` restores the previous validated snapshot before calculating (so historical Davis Cup preservation still has its prior source records), validates the rebuilt dataset, and then publishes the new snapshot. \`refresh-live.yml\` restores the matching snapshot before running \`build_dataset.py\`, verifies that the output embeds the exact same live baseline, and leaves the snapshot unchanged when its checksums are unchanged. The Next Gen sensitivity workflow restores the same history snapshot before producing its historical comparison.

The one-time migration uses the pinned pre-migration seed commit `d2949f955c1806da9754d4840da652258978a85d`, where both generated calculation files and the canonical dataset exist. The migration APK is `v4.2.21`, published at `2026-12-27T15:00:40Z`; its 30-day legacy-URL compatibility window expires at `2027-01-26T15:00:40Z` (UTC). These timestamps and the window length are recorded once in `config/legacy_dataset_compatibility.json`. The `Legacy dataset compatibility guard` workflow checks that `data/latest.json` remains tracked before expiry and is no longer tracked at or after expiry; it runs on pushes, pull requests, daily at 15:05 UTC, and manual dispatch. Both refresh workflows require \`contents: write\` for the dedicated snapshot branch, while read-only research workflows only fetch it.

The snapshot branch is deliberately force-updated as a single-root commit. Do not add a parent history or store unrelated files on it. The new app endpoint is `https://raw.githubusercontent.com/KR1901/court-pace-index/generated-data-snapshot/data/latest.json`; v4.2.21 uses that endpoint first and retains a fallback to the old `main/data/latest.json` URL. After `2027-01-26T15:00:40Z`, a separate retirement PR may stop compatibility publication and remove the tracked `data/latest.json` copy, but only after the window has elapsed and a successful production release has been verified. Devices running pre-v4.2.21 APKs only know the legacy URL; retiring the mirror means those older builds will no longer receive remote dataset updates, although their bundled and already-cached datasets remain available. A fallback added to newer app versions does not update the behaviour of already-installed older APKs. Keep the fallback in the next production release after v4.2.21, then reassess removing it in a later change. Player Stats remains bundled at `app/src/main/assets/player_stats.json`; do not move it in this migration. A history rewrite is a separate controlled operation after compatibility publication stops and all generated files have stopped changing on `main`; preserve a Git bundle archive outside this repository before force-pushing rewritten refs.

## Actions history and artifact retention

The scheduled `.github/workflows/actions-history-cleanup.yml` runs daily at 03:15 UTC and can also be dispatched manually. It uses the GitHub Actions API with the repository's existing Actions write permission. It inventories all workflow runs using pagination and deletes completed history and artifacts only; active runs are never cancelled or deleted.

Push-triggered cleanup runs are dry-run only by default. An explicitly authorized one-time live execution can be triggered by a commit to this policy document or the cleanup workflow whose commit message contains the exact marker `[live-actions-cleanup]`; ordinary pushes remain dry-run. Manual dispatch defaults to live cleanup; set `dry_run: true` to preview candidates without deleting anything. Scheduled daily runs perform live cleanup. The dry-run report records candidate run IDs, workflow names, reasons and artifact IDs without deleting them.

| History / artifact type | Retention rule |
|---|---|
| Failed non-production workflow runs | Apply a 1-day age limit across push, PR, schedule, workflow-run and manual triggers; keep the newest failed run for each non-Android workflow as a diagnostic sample |
| Failed Android CI runs | Apply a 1-day age limit; keep the newest 2 failures per event/branch |
| Latest failed validation for an open PR head | Preserve until that PR head is superseded or the PR closes |
| Latest unresolved production failure (`Refresh dataset`, `Refresh Player Stats`, `Publish app dataset snapshot`, or signed APK release) | Preserve until a newer successful run of that same workflow completes |
| Other failed, timed-out or startup-failed runs | Delete after 1 day, subject to the diagnostic protections above |
| Cancelled workflow runs | Delete after 1 day |
| Skipped workflow runs | Delete after 1 day |
| Successful Android CI on `main` | Keep newest 10 |
| Successful Android CI PR validation | Keep 7 days; preserve the current head of any open PR |
| Successful research/audit/study/backfill/calibration/analysis workflows | Keep newest 2 per workflow |
| Successful Refresh dataset / Refresh Player Stats / Publish app dataset snapshot | Keep newest 5 per workflow |
| Successful Actions history cleanup runs | Keep newest 10 |
| Successful production release runs and GitHub Release APK assets | Preserve all |
| Generated dataset and test diagnostics | Keep newest 10 artifacts |
| Dataset policy audits | Keep newest 10 artifacts |
| Named research report artifact families | Keep newest 2 per known report family |
| Optional debug APK | Keep newest artifact |
| Legacy signing-key recovery artifacts | Delete |
| Unknown/new artifact types | Preserve by default |

The cleanup protects the latest useful failure sample for each non-production workflow, the latest two Android CI failures per event/branch, current open-PR validation and unresolved production failures. A production failure becomes eligible for the 1-day rule only after a newer run of that same production workflow succeeds. Active release dependencies and all active runs are protected.

Deleting a completed workflow run also removes its run logs and attached artifacts. The cleanup therefore protects production release history, recent production refresh hand-offs, active runs and open-PR validation. It removes stale CI noise while retaining the latest usable diagnostic sample. Unknown artifact types are preserved rather than guessed at. No source files, commits, tags, branches, GitHub Releases or APK release assets are deleted by this policy.

The daily cleanup reports scanned/deleted run counts, candidate counts, artifact counts and observed artifact-storage reduction in its Actions job summary. Temporary GitHub API failures are retried where possible; unresolved deletions are reported for the next daily run.
