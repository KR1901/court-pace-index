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

This document records candidates, not completed deletions. The connected GitHub operations available for this maintenance can inspect and update refs but do not expose a branch-delete operation. No branch ref was force-updated or deleted. Remove the 17 candidates through GitHub's branch UI after confirming that the cleanup PR is merged and that no open review or recovery task relies on them.
