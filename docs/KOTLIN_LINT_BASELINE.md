# Kotlin lint baseline

**Measured:** 9 December 2026  
**Scope:** Current `main` codebase at version 4.2.8 / versionCode 70, with the M2 hygiene branch's safe import-ordering fixes applied.

## KtLint

- Gradle plugin: `org.jlleitschuh.gradle.ktlint` 14.2.0
- KtLint engine: 1.8.0
- Baseline: `app/config/ktlint/baseline.xml`
- Initial remaining baseline: **3,057 findings across 61 files**
- Remaining `standard:import-ordering` findings: **0**

Before generating the baseline, the report identified import-ordering issues in application and test sources. These were corrected by sorting imports and removing the duplicate `androidx.compose.ui.semantics.semantics` import in `BoardScreen.kt`. Seven formatting-only violations in `app/build.gradle.kts` were also corrected manually. No repository-wide `ktlintFormat` task was run.

The baseline records the other pre-existing style findings so that subsequent `ktlintCheck` runs can focus on new findings rather than requiring a whole-repository reformat in this hygiene change.

## Detekt

- Plugin: `dev.detekt` 2.0.0-alpha.7
- Baseline: `detekt-baseline.xml`
- Initial baseline: **444 findings**

Only the requested low-noise rule sets are active: `naming`, `style`, `potential-bugs`, and `coroutines`.

## CI behavior

The lint job is separate from the production Android build job and does not change required status-check configuration. It runs `ktlintCheck` and Detekt independently, and uploads the baseline/reports for review.

This is a starting point, not a claim that the existing codebase has zero style or static-analysis debt. New changes should not increase the recorded baseline.
