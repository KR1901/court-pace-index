# Issue #38 — CALC chronology category audit

## Decision boundary

This work is research-only. It does not change the production CALC formula, profile prior, surface weighting, event eligibility, normalisation threshold, bundled ratings or historical series.

The production contract is **chronological pre-event CALC**. For a target event, only whole source editions whose checked-in official ATP Results Archive period is marked actual and ends no later than the target's official start may train its profiles or its normalisation anchor. Overlapping, later and scheduled-only editions are excluded. The target is scored from its own eligible completed matches, but never trains its own profiles or anchor. If no eligible completed anchor exists, production withholds the rating rather than self-normalising.

The three quantities in this study are intentionally different:

1. **Chronological production CALC:** the exact strict event-period production path, including its completed-earlier-event anchor and previous-season fallback.
2. **Retrospective full-season LOEO:** for each target, fit player profiles using all eligible standard ATP matches in the season except that target, including later events. Refit the target-excluded anchor with those same profiles. This is a hindsight sensitivity, not an event-time forecast.
3. **Cross-fitted anchor sensitivity:** keep the target raw score from the strict chronological production calculation, but normalise it against independently calculated strict production raw scores of standard ATP events whose official periods end before the target. It is a normalisation sensitivity only, not an approved replacement.

The older 14-day-quarantine study is not used as the category audit's chronology rule. That heuristic belongs to a separate legacy-source fallback experiment and is not a substitute for the official event-period registry.

## Cohorts and pre-specified rules

The report groups event-seasons into ATP Finals, Grand Slams, Masters 1000, low-sample and 20+ adjusted-side ATP 250s, ATP 500, legacy ATP level-A events whose 250/500 tier is unavailable, Laver Cup, Next Gen ATP Finals, and Davis Cup earlier ties and Final 8. Remaining standard ATP targets are retained in an Other standard ATP cohort so the selection is transparent.

- **Low-sample ATP 250:** a target whose source explicitly identifies it as level 250 and whose strict production sample has fewer than 20 adjusted server sides. The cutoff is fixed before inspecting category results and matches the production stable-normaliser cohort threshold. Exactly 20 sides is not low-sample.
- Historical source rows labelled only with ATP tour level A are not guessed to be ATP 250 or ATP 500. They are reported in a dedicated legacy level-A (250/500 not separated) cohort.
- In the current frozen source snapshot, explicit 250/500 level codes are available for 2026 only. Consequently, the 2016–2025 ATP 250/500 split and the historical low-sample ATP 250 prevalence cannot be estimated from these archive labels; an empty low-sample cohort is not evidence that no historical 250s had small samples.
- The report includes source-tier coverage by year and counts for explicit 250, explicit 500 and unclassified level-A event-seasons. The 2026 holdout's exact identifiable counts and low-sample split are generated from the current source snapshot rather than hard-coded into the method notes.
- Laver Cup is reported independently but is not given a new training or anchor exclusion; the study preserves its current production eligibility.
- Next Gen ATP Finals is a target-only format. Davis Cup is also target-only, is never part of standard ATP profile training or normalisation, and is included only for years/phases supported by the repository's source policy and official date registry. Davis Cup earlier ties and Final 8 are separate cohorts.

## Samples, uncertainty and diagnostics

For each cohort and for the full period, the machine-readable report records event-seasons, distinct seasons and tournament IDs, matches, adjusted-side and profile coverage, profile fallback uses/rates, prior-profile use, training match counts, normalisation-anchor size/mode/distribution, and weighted held-out ace-probability log loss.

Paired comparisons are:
- retrospective LOEO versus chronological production;
- cross-fitted anchor versus chronological production.

The report includes signed and absolute event-rating differences, within-season Spearman rank agreement, and pairwise within-season ranking reversals. Ranking reversals are not estimable for a cohort with only one event per season.

Uncertainty uses 2,000 paired season-cluster bootstrap draws. Seasons are resampled with replacement, then paired event-seasons are resampled within each selected season while preserving that season's original event count. This captures between-season variation even for one-event-per-season cohorts such as ATP Finals and Next Gen. A 95% percentile interval is emitted only when there are at least five paired event-seasons across at least three seasons. Smaller cohorts are explicitly marked as too small rather than being given a misleading interval. Tiny event cohorts such as ATP Finals, Laver Cup, Next Gen and Davis Cup require particular caution.

The 2016–2025 results are the development-period summary; 2026 is reported separately as the later-season holdout. The JSON retains event-level records and exclusions so every aggregate can be traced to its source event-seasons.

## Reproduction

The research workflow runs tools/calc_category_loeo_audit.py after the Python tooling tests. It reads the source caches and data/atp_event_periods.json; it does not scrape ATP pages or write production datasets. The artifact calc-category-loeo-audit.json contains the complete event-level and category-level tables. The workflow summary prints the headline paired deltas.

The script also checks that the re-created strict chronology raw score, normalisation and final rating match compute_speed.season_ratings(..., require_official_periods=True) for each compared target. Any mismatch fails the audit. No numeric category result should be quoted until the corresponding GitHub Actions run completes successfully and its artifact has been inspected.
