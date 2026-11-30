import sys
import unittest
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nextgen_sensitivity_study as study


class NextGenSensitivityStudyTests(unittest.TestCase):
    def test_target_only_event_never_enters_standard_anchor(self):
        raw = {"standard_a": 1.0, "standard_b": 3.0, "nextgen": 100.0}
        sides = {"standard_a": 30, "standard_b": 40, "nextgen": 30}
        anchor, count = study.standard_anchor(raw, sides, minimum_sides=20)

        self.assertEqual(2, count)
        self.assertAlmostEqual(2.0, anchor)

    def test_anchor_fallback_still_excludes_next_gen(self):
        raw = {"standard_small": 0.8, "nextgen": 50.0}
        sides = {"standard_small": 8, "nextgen": 30}
        anchor, count = study.standard_anchor(raw, sides, minimum_sides=20)

        self.assertEqual(1, count)
        self.assertAlmostEqual(0.8, anchor)

    def test_side_weighted_anchor_uses_only_standard_events(self):
        raw = {"standard_a": 1.0, "standard_b": 2.0, "nextgen": 40.0}
        sides = {"standard_a": 10, "standard_b": 30, "nextgen": 100}
        anchor, count = study.standard_anchor(
            raw, sides, minimum_sides=1, weighting="side"
        )

        self.assertEqual(2, count)
        self.assertAlmostEqual(1.75, anchor)

    def test_sensitivity_grid_contains_one_factor_changes_and_baseline(self):
        scenarios = study.sensitivity_configurations()
        self.assertEqual(15, len(scenarios))
        self.assertEqual("production_baseline", scenarios[0]["name"])
        for scenario in scenarios[1:]:
            self.assertEqual(1, len(scenario["overrides"]))


    def test_run_scenario_uses_strict_registry_and_production_anchor_diagnostics(self):
        registry = {"by_source_id": {}}
        rows = [{
            "tourney_level": "F",
            "tourney_name": "Next Gen ATP Finals",
            "winner_id": "p1",
            "loser_id": "p2",
            "winner_name": "Player One",
            "loser_name": "Player Two",
            "w_svpt": "30",
            "l_svpt": "25",
            "w_ace": "8",
            "l_ace": "7",
        }]
        target_clusters = [[0.8, 1.2], [0.9, 1.1]]
        anchor_scores = {
            "standard_a": {"raw": 0.8, "adjustedServerSides": 24, "matches": 12},
            "standard_b": {"raw": 1.2, "adjustedServerSides": 30, "matches": 15},
        }

        def map_event(*args):
            name = args[-1]
            return "nextgen" if str(name).startswith("Next Gen") else str(name).lower().replace(" ", "_")

        def fake_season_ratings(year, source_rows, **kwargs):
            self.assertIs(registry, kwargs["event_period_registry"])
            self.assertTrue(kwargs["require_official_periods"])
            study.compute_speed.event_match_ratio_clusters(source_rows, {}, 0.08)
            study.compute_speed.ensure_event_profiles(source_rows, {}, 0.08)
            study.compute_speed._strict_normalisation_anchor_rows(
                year,
                source_rows,
                {"tournamentId": "nextgen"},
                {},
                0.08,
                registry,
            )
            return {
                "nextgen": {
                    "speed": 1.0,
                    "calculationDiagnostics": {
                        "rawAdjustedEventScore": 1.0,
                        "seasonNormalisation": 1.0,
                        "normalisationAnchorEvents": 2,
                    },
                }
            }

        with (
            patch.object(study.compute_speed, "tournament_id", side_effect=map_event),
            patch.object(study.compute_speed, "event_match_ratio_clusters", return_value=target_clusters),
            patch.object(study.compute_speed, "ensure_event_profiles", return_value={
                "rateable_server_sides": 4,
                "tour_prior_sides": 2,
                "career_history_server_sides": 1,
                "career_history_returner_sides": 1,
                "tour_prior_server_profiles": 1,
                "tour_prior_returner_profiles": 1,
            }),
            patch.object(study.compute_speed, "_strict_completed_event_rows", return_value=[
                {"tourney_name": "Standard A"},
                {"tourney_name": "Standard B"},
            ]),
            patch.object(study.compute_speed, "_normalisation_anchor_event_scores", return_value=anchor_scores),
            patch.object(study.compute_speed, "bootstrap_event_interval", return_value={"low": 0.8, "high": 1.2}),
            patch.object(study.compute_speed, "season_ratings", side_effect=fake_season_ratings) as season_ratings,
        ):
            result = study.run_scenario(
                2024,
                rows,
                study.sensitivity_configurations()[0],
                registry,
                boot_iterations=1000,
            )

        self.assertEqual(1.0, result["rating"])
        self.assertEqual(1.0, result["normaliser"])
        self.assertEqual(2, result["normaliser_event_count"])
        self.assertEqual({"standard_a": 0.8, "standard_b": 1.2}, result["raw_by_event"])
        self.assertEqual(1, season_ratings.call_count)

    def test_robust_match_aggregates_keep_both_sides_inside_match_clusters(self):
        summary = study.aggregate_sensitivity([[1.0, 3.0], [2.0, 2.0], [5.0, 7.0]])

        self.assertEqual(3, summary["match_count"])
        self.assertEqual(6, summary["side_count"])
        self.assertAlmostEqual(20.0 / 6.0, summary["production_side_weighted_mean"])
        self.assertAlmostEqual(10.0 / 3.0, summary["equal_match_mean"])
        self.assertAlmostEqual(2.0, summary["median_match_mean"])


if __name__ == "__main__":
    unittest.main()
