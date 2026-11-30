# Historical branch retirement audit

**Reviewed: 30 November 2026**  
**Base used for comparison:** `main` at `561791a85542b9055c33a7c4a82b905390cf01f0`.

The repository had 59 visible branches including `main` and `chore/cleanup`. Every other branch was compared with `main`. Seventeen branches had zero commits ahead of `main` (strictly behind; no unique commits) and are candidates for deletion after the cleanup PR is merged:

- `analysis/expected-aces-formula-comparison`
- `fix/chronological-loeo-davis-cup-coverage`
- `fix/completed-events-use-final-loeo-calc`
- `fix/davis-cup-source-coverage-diagnostics`
- `fix/davis-cup-tml-live-and-loeo-research`
- `fix/davis-cup-validated-history-window`
- `fix/daviscup-calc-window-2016-2024`
- `fix/dynamic-current-season-ta-comparison-tests`
- `fix/exclude-davis-cup-ta-fallback`
- `fix/live-tournament-discovery-and-refresh`
- `fix/match-level-chronology-utc`
- `fix/serialize-dataset-publish-workflows`
- `maintenance/actions-quota-guardrails-2026-11-17`
- `maintenance/actions-usage-2026-11-17`
- `maintenance/keep-test-only-changes-out-of-full-refresh`
- `release/4.1.5-and-version-refresh-trigger`
- `research/loeo-normalisation-crossfit-audit`

The remaining 40 non-default branches had one or more commits not reachable from `main`. They are **not approved for bulk deletion**. This includes backup branches, the signing-identity/security branch, the open PR #24 head, and feature/research branches with unique work. A stale-looking name or large behind-count is not enough to prove a branch is disposable.

## Deletion status

The guarded retirement workflow ran on **30 November 2026** after PR #55 merged.

- Push-triggered run [#46380431674](https://github.com/KR1901/court-pace-index/actions/runs/46380431674) completed successfully.
- All **17 original stale candidates** listed above were deleted after fresh exact-tip, ancestry-to-current-main, branch-protection and open-PR checks.
- The squash-merged `chore/cleanup` head from PR #54 was also deleted after validating the exact merged PR and head SHA.
- The run reported **18 deleted, 0 skipped**. No branch was force-updated.
- The 40 branches containing unique work were retained, including the open PR #24 head.

The repository's native `delete_branch_on_merge` setting remains disabled. `.github/workflows/branch-retirement.yml` now performs equivalent guarded cleanup for eligible same-repository merged PR head branches. A squash-merged PR head is validated using its merged PR number and exact head SHA rather than incorrectly requiring the original commit to be an ancestor of `main`.

The separate PR #55 head was deleted by follow-up run [#46380790397](https://github.com/KR1901/court-pace-index/actions/runs/46380790397), which validated the exact merged PR #55 number and head SHA. The repository now has 41 branches: `main` plus the 40 branches with unique work.
