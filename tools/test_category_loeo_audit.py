import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from calc_category_loeo_audit import (
    classify_event,
    completed_standard_event_ids_before_target,
    summarize_category,
)


def method_record(rating, normalisation=1.0):
    return {
        "rating": rating,
        "raw": rating * normalisation,
        "normalisation": normalisation,
        "matches": 8,
        "adjustedServerSides": 16,
        "totalServerSides": 16,
        "totalServicePoints": 1600.0,
        "logLoss": 430.0,
        "serverProfilesMatched": 12,
        "returnerProfilesMatched": 11,
        "serverProfilesFallback": 4,
        "returnerProfilesFallback": 5,
        "tourPriorServerSideUses": 2,
        "tourPriorReturnerSideUses": 3,
        "careerHistoryServerSides": 6,
        "careerHistoryReturnerSides": 7,
        "normalisationAnchorEvents": 4,
        "normalisationAnchorMatches": 40,
        "normalisationAnchorAdjustedServerSides": 80,
        "normalisationAnchorMode": "fixture",
    }


class CategoryAuditTests(unittest.TestCase):
    def test_special_cohorts_are_separate(self):
        self.assertEqual("ATP Finals", classify_event("atpfinals", {"F"}, 32))
        self.assertEqual("Grand Slams", classify_event("rolandgarros", {"G"}, 64))
        self.assertEqual("Masters 1000", classify_event("rome", {"M"}, 64))
        self.assertEqual("Laver Cup", classify_event("lavercup", {"A"}, 14))
        self.assertEqual("Next Gen ATP Finals", classify_event("nextgen", {"F"}, 12))
        self.assertEqual("Davis Cup — earlier ties", classify_event("daviscup", {"D"}, 80))
        self.assertEqual("Davis Cup — Final 8", classify_event("daviscupfinal8", {"D"}, 28))

    def test_low_sample_250_threshold_is_strictly_below_twenty_adjusted_sides(self):
        self.assertEqual(
            "ATP 250 — low sample (<20 adjusted sides)",
            classify_event("some250", {"250"}, 19),
        )
        self.assertEqual(
            "ATP 250 — 20+ adjusted sides",
            classify_event("some250", {"250"}, 20),
        )
        self.assertEqual(
            "ATP 250 — sample unavailable",
            classify_event("some250", {"250"}, None),
        )

    def test_tierless_atp_umbrella_is_not_guessed_to_be_a_250(self):
        self.assertEqual(
            "ATP Tour — legacy level A (250/500 not separated)",
            classify_event("someevent", {"A"}, 8),
        )
        self.assertEqual("ATP 500", classify_event("some500", {"500"}, 24))

    def test_one_event_per_season_bootstrap_captures_between_season_variation(self):
        items = []
        for year, chronological_rating in zip(
            (2019, 2020, 2021, 2022, 2023),
            (1.10, 1.20, 1.30, 1.40, 1.50),
        ):
            items.append({
                "year": year,
                "event": "atpfinals",
                "matches": 8,
                "profileTrainingMatches": {"retrospective": 100, "chronological": 60},
                "retrospective": method_record(1.0),
                "chronological": method_record(chronological_rating),
                "crossFitted": method_record(chronological_rating),
            })

        result = summarize_category(items, bootstrap_iterations=2000, seed=381)
        bootstrap = result["comparisons"]["retrospective_vs_chronological"]["pairedBootstrap95"]
        self.assertEqual(
            "paired-season-cluster-bootstrap-within-season-event-resampling",
            bootstrap["method"],
        )
        self.assertEqual(5, bootstrap["resampledSeasonClusters"])
        self.assertLess(
            bootstrap["meanSignedDifference95CI"][0],
            bootstrap["meanSignedDifference95CI"][1],
        )

    def test_cross_fitted_anchor_requires_all_alias_sources_to_be_officially_complete(self):
        def event_period(tournament_id, event_id, end_exclusive):
            return {
                "season": 2019,
                "tournamentId": tournament_id,
                "eventId": event_id,
                "sourceKind": "results_archive",
                "dateStatus": "actual",
                "_start_utc": datetime(2019, 1, 1, tzinfo=timezone.utc),
                "_end_utc_exclusive": end_exclusive,
            }

        target = {
            "season": 2019,
            "eventId": "target",
            "_event_keys": {(2019, "target")},
            "_start_utc": datetime(2019, 2, 1, tzinfo=timezone.utc),
        }
        chronology = {
            "madrid": [{"tourney_id": "m1"}, {"tourney_id": "m2"}],
            "later": [{"tourney_id": "later1"}],
            "mismatch": [{"tourney_id": "bad1"}],
            "nextgen": [{"tourney_id": "ng1"}],
            "daviscup": [{"tourney_id": "dc1"}],
            "target": [{"tourney_id": "target1"}],
        }
        registry = {
            "by_source_id": {
                (2019, "m1"): event_period(
                    "madrid", "madrid-edition-1", datetime(2019, 1, 15, tzinfo=timezone.utc),
                ),
                (2019, "m2"): event_period(
                    "madrid", "madrid-edition-2", datetime(2019, 1, 18, tzinfo=timezone.utc),
                ),
                (2019, "later1"): event_period(
                    "later", "later-edition", datetime(2019, 2, 2, tzinfo=timezone.utc),
                ),
                (2019, "bad1"): event_period(
                    "other", "other-edition", datetime(2019, 1, 20, tzinfo=timezone.utc),
                ),
                (2019, "ng1"): event_period(
                    "nextgen", "nextgen-edition", datetime(2019, 1, 10, tzinfo=timezone.utc),
                ),
                (2019, "dc1"): event_period(
                    "daviscup", "daviscup-edition", datetime(2019, 1, 12, tzinfo=timezone.utc),
                ),
                (2019, "target1"): event_period(
                    "target", "target", datetime(2019, 1, 30, tzinfo=timezone.utc),
                ),
            },
        }

        completed = completed_standard_event_ids_before_target(
            chronology, "target", target, 2019, registry,
        )
        self.assertEqual({"madrid"}, completed)

    def test_same_tournament_from_prior_season_can_anchor_current_target(self):
        def event_period(tournament_id, event_id, season, start, end):
            return {
                "season": season,
                "tournamentId": tournament_id,
                "eventId": event_id,
                "sourceKind": "results_archive",
                "dateStatus": "actual",
                "_start_utc": start,
                "_end_utc_exclusive": end,
            }

        target_start = datetime(2026, 11, 15, tzinfo=timezone.utc)
        previous_end = datetime(2025, 11, 24, tzinfo=timezone.utc)
        target = {
            "season": 2026,
            "eventId": "atpfinals-2026",
            "_event_keys": {(2026, "atpfinals-2026")},
            "_start_utc": target_start,
        }
        chronology = {
            "atpfinals": [{"tourney_id": "2025-605"}],
            "atpfinals-target": [{"tourney_id": "2026-605"}],
        }
        registry = {
            "by_source_id": {
                (2025, "2025-605"): event_period(
                    "atpfinals", "atpfinals-2025", 2025,
                    datetime(2025, 11, 16, tzinfo=timezone.utc), previous_end,
                ),
                (2026, "2026-605"): event_period(
                    "atpfinals-target", "atpfinals-2026", 2026,
                    target_start, datetime(2026, 11, 23, tzinfo=timezone.utc),
                ),
            },
        }

        completed = completed_standard_event_ids_before_target(
            chronology, "atpfinals-target", target, 2025, registry,
        )
        self.assertEqual({"atpfinals"}, completed)

    def test_paired_stratified_summary_reports_reversals_coverage_and_uncertainty(self):
        items = []
        for year in (2019, 2020, 2021):
            # The order is intentionally reversed between retrospective and chronological.
            for index, (event, retro, chrono, cross) in enumerate((
                ("event-a", 1.00, 1.20, 1.10),
                ("event-b", 1.20, 1.00, 1.05),
            )):
                items.append({
                    "year": year,
                    "event": event,
                    "matches": 8,
                    "profileTrainingMatches": {
                        "retrospective": 300,
                        "chronological": 120,
                    },
                    "retrospective": method_record(retro, 1.1),
                    "chronological": method_record(chrono, 0.9),
                    "crossFitted": method_record(cross, 1.0),
                })

        result = summarize_category(items, bootstrap_iterations=200, seed=381)

        first = result["comparisons"]["retrospective_vs_chronological"]
        self.assertEqual(6, first["pairedEventSeasons"])
        self.assertEqual(3, first["rankDiagnostics"]["pairwiseRankingReversals"])
        self.assertEqual(3, first["rankDiagnostics"]["comparableEventPairs"])
        self.assertEqual("estimated", first["pairedBootstrap95"]["status"])
        self.assertEqual(200, first["pairedBootstrap95"]["iterations"])
        self.assertEqual(1800, result["coverage"]["retrospective"]["profileTrainingMatches"])
        self.assertEqual(720, result["coverage"]["chronological"]["profileTrainingMatches"])
        self.assertGreater(
            result["coverage"]["chronological"]["profileFallbackRate"], 0,
        )
        self.assertEqual(
            6, result["normalisationAnchorDistribution"]["chronological"]["normalisation"]["n"],
        )
        self.assertEqual(
            6, result["normalisationAnchorDistribution"]["chronological"]["anchorEvents"]["n"],
        )

    def test_small_single_event_cohort_does_not_publish_spurious_bootstrap_interval(self):
        items = [{
            "year": year,
            "event": "atpfinals",
            "matches": 8,
            "profileTrainingMatches": {"retrospective": 100, "chronological": 60},
            "retrospective": method_record(1.0),
            "chronological": method_record(1.1),
            "crossFitted": method_record(1.05),
        } for year in (2024, 2025)]
        result = summarize_category(items, bootstrap_iterations=100)
        ci = result["comparisons"]["retrospective_vs_chronological"]["pairedBootstrap95"]
        self.assertEqual("not_estimated_small_cohort", ci["status"])
        self.assertEqual(0, ci["iterations"])


if __name__ == "__main__":
    unittest.main()
