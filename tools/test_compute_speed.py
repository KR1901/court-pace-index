import csv
import hashlib
import io
import json
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compute_speed
from davis_cup_policy import (
    is_supported_davis_cup_calculation_year,
    validate_current_season_davis_cup,
)
from atp_event_periods import load_event_periods, period_for_rows


def profile(
    player_id,
    name,
    *,
    serve_rate=None,
    concede_rate=0.08,
    concede_rate_source="pooled-fallback",
    concede_matches=0,
    concede_service_points=0.0,
    clay_aces=0.0,
    clay_points=0.0,
    clay_matches=0,
    hard_grass_aces=0.0,
    hard_grass_points=0.0,
    hard_grass_matches=0,
    serve_matches=0,
    clay_return_aces=0.0,
    clay_return_points=0.0,
    clay_return_matches=0,
    hard_grass_return_aces=0.0,
    hard_grass_return_points=0.0,
    hard_grass_return_matches=0,
    pooled_serve_aces=None,
    pooled_serve_points=None,
    pooled_serve_matches=None,
    pooled_return_aces=None,
    pooled_return_points=None,
    pooled_return_matches=None,
):
    return {
        "id": player_id,
        "name": name,
        "serve_rate": serve_rate,
        "concede_rate": concede_rate,
        "concede_rate_source": concede_rate_source,
        "concede_matches": concede_matches,
        "concede_service_points": concede_service_points,
        "serve_matches": serve_matches,
        "clay_matches": clay_matches,
        "hard_grass_matches": hard_grass_matches,
        "return_points": 1000.0,
        "clay_aces": clay_aces,
        "clay_service_points": clay_points,
        "hard_grass_aces": hard_grass_aces,
        "hard_grass_service_points": hard_grass_points,
        "pooled_serve_aces": (
            clay_aces + hard_grass_aces if pooled_serve_aces is None else pooled_serve_aces
        ),
        "pooled_serve_points": (
            clay_points + hard_grass_points if pooled_serve_points is None else pooled_serve_points
        ),
        "pooled_serve_matches": (
            clay_matches + hard_grass_matches if pooled_serve_matches is None else pooled_serve_matches
        ),
        "pooled_return_aces": (
            (concede_rate or 0.0) * concede_service_points
            if pooled_return_aces is None else pooled_return_aces
        ),
        "pooled_return_points": (
            concede_service_points
            if pooled_return_points is None else pooled_return_points
        ),
        "pooled_return_matches": (
            concede_matches
            if pooled_return_matches is None else pooled_return_matches
        ),
        "clay_return_aces": clay_return_aces,
        "clay_return_points": clay_return_points,
        "clay_return_matches": clay_return_matches,
        "hard_grass_return_aces": hard_grass_return_aces,
        "hard_grass_return_points": hard_grass_return_points,
        "hard_grass_return_matches": hard_grass_return_matches,
    }


class ArchiveDownloadRetryTests(unittest.TestCase):
    def test_retries_transient_503_then_returns_complete_payload(self):
        error = HTTPError(
            compute_speed.MIRROR.format(1991),
            503,
            "Backend.max_conn reached",
            {"Retry-After": "0"},
            None,
        )
        payload = b"tourney_id,tourney_level\n1991-1,G\n"
        with patch.object(
            compute_speed.urllib.request,
            "urlopen",
            side_effect=[error, io.BytesIO(payload)],
        ) as urlopen, patch.object(compute_speed.time, "sleep") as sleep:
            result = compute_speed.download_archive_csv(1991)

        self.assertEqual(payload, result)
        self.assertEqual(2, urlopen.call_count)
        sleep.assert_called_once_with(1.0)

    def test_zero_retry_after_keeps_exponential_backoff_when_repeated(self):
        errors = [
            HTTPError(
                compute_speed.MIRROR.format(1991),
                503,
                "Backend.max_conn reached",
                {"Retry-After": "0"},
                None,
            )
            for _ in range(3)
        ]
        payload = b"tourney_id,tourney_level\n1991-1,G\n"
        with patch.object(
            compute_speed.urllib.request,
            "urlopen",
            side_effect=[*errors, io.BytesIO(payload)],
        ) as urlopen, patch.object(compute_speed.time, "sleep") as sleep:
            result = compute_speed.download_archive_csv(1991)

        self.assertEqual(payload, result)
        self.assertEqual(4, urlopen.call_count)
        self.assertEqual([1.0, 2.0, 4.0], [call.args[0] for call in sleep.call_args_list])

    def test_does_not_retry_permanent_404(self):
        error = HTTPError(
            compute_speed.MIRROR.format(1991), 404, "Not Found", {}, None
        )
        with patch.object(
            compute_speed.urllib.request, "urlopen", side_effect=error
        ) as urlopen, patch.object(compute_speed.time, "sleep") as sleep:
            with self.assertRaises(HTTPError):
                compute_speed.download_archive_csv(1991)

        self.assertEqual(1, urlopen.call_count)
        sleep.assert_not_called()

class TmlCurrentSeasonFeedTests(unittest.TestCase):
    def valid_payload(self, year=2026):
        return (
            "tourney_id,tourney_name,tourney_level,tourney_date,match_num,"
            "winner_id,winner_name,loser_id,loser_name,score,w_ace,w_svpt,l_ace,l_svpt\n"
            f"{year}-339,Brisbane,250,{year}0104,1,P1,Player One,P2,Player Two,6-4 6-4,5,70,3,65\n"
        ).encode("utf-8")

    def test_parser_accepts_utf8_bom_leading_header_space_and_reordered_columns(self):
        payload = (
            "\ufeff w_svpt , tourney_date , tourney_id , tourney_name , tourney_level , "
            "match_num , winner_id , winner_name , loser_id , loser_name , score , w_ace , l_ace , l_svpt \n"
            "70,20260104,2026-339,Brisbane,250,1,P1,Player One,P2,Player Two,6-4 6-4,5,3,65\n"
        ).encode("utf-8")

        rows = compute_speed.parse_tml_current_csv(payload)

        self.assertEqual(1, len(rows))
        self.assertEqual("2026-339", rows[0]["tourney_id"])
        self.assertEqual("70", rows[0]["w_svpt"])
        self.assertEqual("65", rows[0]["l_svpt"])

    def test_load_preserves_tourney_id_when_fresh_tml_payload_has_utf8_bom(self):
        year = compute_speed.date.today().year
        payload = bytes.fromhex("efbbbf") + self.valid_payload(year)
        parsed = compute_speed.parse_tml_current_csv(payload)

        with tempfile.TemporaryDirectory() as directory:
            with patch.object(compute_speed, "CACHE", directory):
                with patch.object(compute_speed, "download_tml_current_csv", return_value=(payload, parsed)):
                    with patch.object(compute_speed, "load_tml_ongoing_matches", return_value=([], None)):
                        rows = compute_speed.load(year)

        self.assertEqual(1, len(rows))
        self.assertEqual(f"{year}-339", rows[0]["tourney_id"])
        self.assertEqual("Brisbane", rows[0]["tourney_name"])

    def test_load_preserves_tourney_id_when_using_fresh_bom_cache(self):
        year = compute_speed.date.today().year
        payload = bytes.fromhex("efbbbf") + self.valid_payload(year)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / f"tml_atp_matches_{year}.csv"
            metadata_path = Path(str(path) + ".meta.json")
            path.write_bytes(payload)
            metadata = {
                "source": "TennisMyLife ATP Match Database",
                "url": compute_speed.TML_CURRENT_URL.format(year),
                "fetchedAtUtc": datetime.now(timezone.utc).isoformat(),
                "latestMatchDate": f"{year}0104",
                "matchRows": 1,
                "bytes": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest(),
            }
            metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

            with patch.object(compute_speed, "CACHE", directory):
                with patch.object(compute_speed, "download_tml_current_csv", side_effect=OSError("temporary outage")):
                    with patch.object(compute_speed, "load_tml_ongoing_matches", return_value=([], None)):
                        rows = compute_speed.load(year)

        self.assertEqual(1, len(rows))
        self.assertEqual(f"{year}-339", rows[0]["tourney_id"])
        self.assertEqual("Brisbane", rows[0]["tourney_name"])

    def test_parser_remaps_munich_before_rome_source_id_collision_reaches_coverage(self):
        payload = (
            "tourney_id,tourney_name,tourney_level,tourney_date,match_num,"
            "winner_id,winner_name,loser_id,loser_name,score,w_ace,w_svpt,l_ace,l_svpt\n"
            "2026-416,Munich,500,20260413,1,P1,Player One,P2,Player Two,6-4 6-4,5,70,3,65\n"
            "2026-0416,Munich,500,20260414,2,P5,Player Five,P6,Player Six,6-3 6-4,4,68,2,64\n"
            "2026-416,Rome Masters,M,20260506,1,P3,Player Three,P4,Player Four,6-3 6-4,4,68,2,64\n"
        ).encode("utf-8")

        rows = compute_speed.parse_tml_current_csv(payload)

        self.assertEqual(
            ["2026-308", "2026-0308", "2026-416"],
            [row["tourney_id"] for row in rows],
        )
        self.assertEqual(
            ["munich", "munich", "rome"],
            [compute_speed._row_tournament_id(row) for row in rows],
        )
        self.assertNotEqual(
            compute_speed.source_match_key(rows[0]),
            compute_speed.source_match_key(rows[2]),
        )

        coverage = compute_speed.audit_source_coverage(
            rows,
            2026,
            load_event_periods(),
            tournament_id_resolver=compute_speed._row_tournament_id,
            require_actual=True,
        )
        self.assertTrue(coverage["dateCoverageComplete"])
        self.assertEqual(3, coverage["coveredSourceEvents"])
        self.assertEqual([], coverage["missingSourceEventIds"])

    def test_ongoing_feed_remaps_the_same_munich_rome_source_id_collision(self):
        payload = (
            "tourney_id,tourney_name,tourney_level,tourney_date,match_num,"
            "winner_id,winner_name,loser_id,loser_name,score,w_ace,w_svpt,l_ace,l_svpt\n"
            "2026-416,Munich,500,20260414,2,P1,Player One,P2,Player Two,6-4 6-4,5,70,3,65\n"
        ).encode("utf-8")

        with tempfile.TemporaryDirectory() as directory:
            with patch.object(compute_speed, "CACHE", directory):
                with patch.object(
                    compute_speed.urllib.request, "urlopen", return_value=io.BytesIO(payload)
                ):
                    rows, metadata = compute_speed.load_tml_ongoing_matches(2026)

        self.assertIsNotNone(metadata)
        self.assertEqual(1, len(rows))
        self.assertEqual("2026-308", rows[0]["tourney_id"])
        self.assertEqual("munich", compute_speed._row_tournament_id(rows[0]))

    def test_load_uses_the_completed_previous_season_tml_annual_csv(self):
        year = compute_speed.date.today().year - 1
        payload = self.valid_payload(year)
        parsed = compute_speed.parse_tml_current_csv(payload)
        compute_speed.TML_HISTORICAL_ROWS_BY_YEAR.pop(year, None)
        compute_speed.SOURCE_BY_YEAR.pop(year, None)
        compute_speed.SOURCE_METADATA_BY_YEAR.pop(year, None)

        try:
            with tempfile.TemporaryDirectory() as directory:
                with patch.object(compute_speed, "CACHE", directory):
                    with patch.object(
                        compute_speed, "download_tml_current_csv", return_value=(payload, parsed)
                    ) as download:
                        with patch.object(
                            compute_speed, "load_archive_rows", side_effect=AssertionError("archive fallback used")
                        ) as archive:
                            with patch.object(
                                compute_speed, "load_tml_ongoing_matches",
                                side_effect=AssertionError("historical season must not use the live supplement"),
                            ):
                                rows = compute_speed.load(year)

            self.assertEqual(1, len(rows))
            self.assertEqual(f"{year}-339", rows[0]["tourney_id"])
            self.assertEqual(compute_speed.TML_HISTORICAL_DAVIS_CUP_SOURCE,
                             compute_speed.SOURCE_BY_YEAR[year])
            self.assertEqual(len(parsed), compute_speed.SOURCE_METADATA_BY_YEAR[year]["matchRows"])
            self.assertEqual(hashlib.sha256(payload).hexdigest(),
                             compute_speed.SOURCE_METADATA_BY_YEAR[year]["sha256"])
            download.assert_called_once_with(year)
            archive.assert_not_called()
        finally:
            compute_speed.TML_HISTORICAL_ROWS_BY_YEAR.pop(year, None)
            compute_speed.SOURCE_BY_YEAR.pop(year, None)
            compute_speed.SOURCE_METADATA_BY_YEAR.pop(year, None)

    def test_explicitly_validated_tml_season_keeps_its_annual_source_after_multiple_rollovers(self):
        year = 2026
        active_date = date(2028, 1, 1)
        future_date_type = type(
            "FutureDate", (), {"today": classmethod(lambda cls: active_date)}
        )
        payload = self.valid_payload(year)
        parsed = compute_speed.parse_tml_current_csv(payload)
        compute_speed.TML_HISTORICAL_ROWS_BY_YEAR.pop(year, None)
        compute_speed.SOURCE_BY_YEAR.pop(year, None)
        compute_speed.SOURCE_METADATA_BY_YEAR.pop(year, None)

        try:
            with tempfile.TemporaryDirectory() as directory:
                with patch.object(compute_speed, "CACHE", directory):
                    with patch.object(compute_speed, "date", future_date_type):
                        with patch.object(
                            compute_speed, "download_tml_current_csv", return_value=(payload, parsed)
                        ) as download:
                            with patch.object(
                                compute_speed, "load_archive_rows", side_effect=AssertionError("archive fallback used")
                            ):
                                rows = compute_speed.load(year)

            self.assertEqual(1, len(rows))
            self.assertEqual(compute_speed.TML_HISTORICAL_DAVIS_CUP_SOURCE,
                             compute_speed.SOURCE_BY_YEAR[year])
            download.assert_called_once_with(year)
        finally:
            compute_speed.TML_HISTORICAL_ROWS_BY_YEAR.pop(year, None)
            compute_speed.SOURCE_BY_YEAR.pop(year, None)
            compute_speed.SOURCE_METADATA_BY_YEAR.pop(year, None)

    def test_load_uses_a_fresh_verified_tml_cache_for_the_previous_season_on_outage(self):
        year = compute_speed.date.today().year - 1
        payload = self.valid_payload(year)
        compute_speed.TML_HISTORICAL_ROWS_BY_YEAR.pop(year, None)
        compute_speed.SOURCE_BY_YEAR.pop(year, None)
        compute_speed.SOURCE_METADATA_BY_YEAR.pop(year, None)

        try:
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / f"tml_atp_matches_{year}.csv"
                metadata_path = Path(str(path) + ".meta.json")
                path.write_bytes(payload)
                metadata_path.write_text(json.dumps({
                    "source": "TennisMyLife ATP Match Database",
                    "url": compute_speed.TML_CURRENT_URL.format(year),
                    "fetchedAtUtc": datetime.now(timezone.utc).isoformat(),
                    "latestMatchDate": f"{year}0104",
                    "matchRows": 1,
                    "bytes": len(payload),
                    "sha256": hashlib.sha256(payload).hexdigest(),
                }), encoding="utf-8")

                with patch.object(compute_speed, "CACHE", directory):
                    with patch.object(
                        compute_speed, "download_tml_current_csv", side_effect=OSError("temporary outage")
                    ):
                        rows = compute_speed.load(year)

            self.assertEqual(1, len(rows))
            self.assertEqual(f"{year}-339", rows[0]["tourney_id"])
            self.assertEqual(compute_speed.TML_HISTORICAL_DAVIS_CUP_SOURCE,
                             compute_speed.SOURCE_BY_YEAR[year])
            self.assertEqual(compute_speed.TML_HISTORICAL_DAVIS_CUP_SOURCE,
                             compute_speed.SOURCE_METADATA_BY_YEAR[year]["source"])
        finally:
            compute_speed.TML_HISTORICAL_ROWS_BY_YEAR.pop(year, None)
            compute_speed.SOURCE_BY_YEAR.pop(year, None)
            compute_speed.SOURCE_METADATA_BY_YEAR.pop(year, None)

    def test_parser_rejects_non_csv_or_missing_required_columns(self):
        with self.assertRaisesRegex(ValueError, "missing required header fields"):
            compute_speed.parse_tml_current_csv(
                b"<!doctype html><html><body>Temporary maintenance</body></html>"
            )

    def test_download_retries_malformed_response_then_accepts_valid_csv(self):
        payload = self.valid_payload()
        with patch.object(
            compute_speed.urllib.request,
            "urlopen",
            side_effect=[io.BytesIO(b"<html>temporary edge response</html>"), io.BytesIO(payload)],
        ) as urlopen, patch.object(compute_speed.time, "sleep") as sleep:
            downloaded, rows = compute_speed.download_tml_current_csv(2026)

        self.assertEqual(payload, downloaded)
        self.assertEqual(1, len(rows))
        self.assertEqual("2026-339", rows[0]["tourney_id"])
        self.assertEqual(2, urlopen.call_count)
        sleep.assert_called_once_with(1.0)

    def test_download_does_not_retry_permanent_not_found(self):
        error = HTTPError(
            compute_speed.TML_CURRENT_URL.format(2026),
            404,
            "Not Found",
            {},
            None,
        )
        with patch.object(
            compute_speed.urllib.request, "urlopen", side_effect=error
        ) as urlopen, patch.object(compute_speed.time, "sleep") as sleep:
            with self.assertRaises(HTTPError):
                compute_speed.download_tml_current_csv(2026)

        self.assertEqual(1, urlopen.call_count)
        sleep.assert_not_called()



class HistoricalCalculationDiagnosticsTests(unittest.TestCase):
    def test_davis_cup_and_final8_publication_policies_are_separate(self):
        tml = "TennisMyLife ATP Match Database + ongoing_tourneys.csv"
        self.assertTrue(is_supported_davis_cup_calculation_year("daviscup", 2024))
        self.assertTrue(is_supported_davis_cup_calculation_year("daviscup", 2026, source=tml))
        self.assertTrue(is_supported_davis_cup_calculation_year("daviscupfinal8", 2026, source=tml))
        self.assertTrue(is_supported_davis_cup_calculation_year(
            "daviscup", 2026, source=compute_speed.TML_HISTORICAL_DAVIS_CUP_SOURCE,
            current_year=2027,
        ))
        self.assertTrue(is_supported_davis_cup_calculation_year(
            "daviscupfinal8", 2026, source=compute_speed.TML_HISTORICAL_DAVIS_CUP_SOURCE,
            current_year=2027,
        ))
        self.assertFalse(is_supported_davis_cup_calculation_year("daviscupfinal8", 2025, source=tml))
        self.assertFalse(is_supported_davis_cup_calculation_year("daviscupfinal8", 2026))
        self.assertFalse(is_supported_davis_cup_calculation_year("daviscup", 2026))

    def test_davis_cup_policy_rolls_forward_to_2027_without_releasing_unvalidated_sources(self):
        tml = "TennisMyLife ATP Match Database + ongoing_tourneys.csv"
        self.assertTrue(is_supported_davis_cup_calculation_year(
            "daviscup", 2027, source=tml, current_year=2027,
        ))
        self.assertTrue(is_supported_davis_cup_calculation_year(
            "daviscupfinal8", 2027, source=tml, current_year=2027,
        ))
        self.assertFalse(is_supported_davis_cup_calculation_year(
            "daviscup", 2027, source="Jeff Sackmann ATP archive", current_year=2027,
        ))
        self.assertFalse(is_supported_davis_cup_calculation_year(
            "daviscupfinal8", 2027, source=None, current_year=2027,
        ))
        self.assertTrue(is_supported_davis_cup_calculation_year(
            "daviscup", 2026, source=tml, current_year=2027,
        ))
        self.assertTrue(is_supported_davis_cup_calculation_year(
            "daviscupfinal8", 2026, source=tml, current_year=2027,
        ))
        # The completed 2027 annual CSV is the explicit historical source after rollover.
        historical_tml = compute_speed.TML_HISTORICAL_DAVIS_CUP_SOURCE
        self.assertTrue(is_supported_davis_cup_calculation_year(
            "daviscup", 2027, source=historical_tml, current_year=2028,
        ))
        self.assertTrue(is_supported_davis_cup_calculation_year(
            "daviscupfinal8", 2027, source=historical_tml, current_year=2028,
        ))
        # A just-completed source remains preservable under its earlier current-feed label.
        self.assertTrue(is_supported_davis_cup_calculation_year(
            "daviscup", 2027, source=tml, current_year=2028,
        ))
        self.assertTrue(is_supported_davis_cup_calculation_year(
            "daviscupfinal8", 2027, source=tml, current_year=2028,
        ))
        self.assertFalse(is_supported_davis_cup_calculation_year(
            "daviscup", 2028, source="Jeff Sackmann ATP archive", current_year=2028,
        ))

    def test_early_2027_empty_validated_davis_cup_audit_does_not_require_phase_ratings(self):
        tml = "TennisMyLife ATP Match Database + ongoing_tourneys.csv"
        zero_phase = {
            "sourceRowsAfterMerge": 0, "excludedDoubles": 0, "rowsWithoutPlayerIds": 0,
            "identifiedSingles": 0, "scorelessSingles": 0, "walkoverOrNoPlaySingles": 0,
            "completedPlayedSingles": 0, "completedWithValidServeStats": 0,
            "completedMissingServeStats": 0, "completedMalformedStats": 0,
        }
        audit = {
            **zero_phase, "source": tml, "validatedSource": True,
            "phases": {"restOfDavisCup": dict(zero_phase), "final8": dict(zero_phase)},
        }
        history = {"season_sources": {"2027": tml}, "seasons": {"2027": {}}}
        result = validate_current_season_davis_cup(history, audit, 2027)
        self.assertEqual("validated", result["status"])
        self.assertIn("0 valid-stat matches", result["message"])

    def test_missing_early_season_davis_cup_source_does_not_block_2027_refresh(self):
        result = validate_current_season_davis_cup(
            {"season_sources": {}, "seasons": {}}, None, 2027,
        )
        self.assertEqual("not_available", result["status"])

    def test_missing_davis_cup_audit_is_rejected_when_the_validated_source_is_selected(self):
        tml = "TennisMyLife ATP Match Database + ongoing_tourneys.csv"
        with self.assertRaisesRegex(RuntimeError, "has no coverage audit"):
            validate_current_season_davis_cup(
                {"season_sources": {"2027": tml}}, None, 2027,
            )


    def test_validated_davis_cup_phase_ratings_survive_when_their_season_becomes_historical(self):
        tml = "TennisMyLife ATP Match Database + ongoing_tourneys.csv"
        previous = {
            "season_sources": {"2026": tml},
            "davis_cup_coverage": {
                "2026": {"source": tml, "validatedSource": True, "identifiedSingles": 187},
            },
            "source_metadata": {"2026": {"sha256": "validated-tml-snapshot"}},
            "seasons": {
                "2026": {
                    "rome": {"speed": 1.22, "matches": 31, "adjustedServerSides": 62},
                    "daviscup": {
                        "speed": 1.138, "matches": 148, "adjustedServerSides": 296,
                        "calculationDiagnostics": {"chronologyRule": "strictly_before_target_local_match_day"},
                    },
                    "daviscupfinal8": {
                        "speed": 1.203, "matches": 6, "adjustedServerSides": 12,
                        "calculationDiagnostics": {"chronologyRule": "strictly_before_target_local_match_day"},
                    },
                },
            },
        }
        freshly_recalculated = {
            "rome": {"speed": 1.30, "matches": 31, "adjustedServerSides": 62},
            "daviscup": {"speed": 1.11, "matches": 150, "adjustedServerSides": 300},
            "daviscupfinal8": {"speed": 1.25, "matches": 8, "adjustedServerSides": 16},
        }

        merged, source, retained = compute_speed.preserve_validated_davis_cup_history(
            2026,
            freshly_recalculated,
            "Jeff Sackmann ATP archive",
            previous,
            current_year=2027,
        )

        self.assertEqual({"daviscup", "daviscupfinal8"}, set(retained))
        self.assertEqual(tml, source)
        self.assertEqual(1.138, merged["daviscup"]["speed"])
        self.assertEqual(1.203, merged["daviscupfinal8"]["speed"])
        self.assertEqual(1.30, merged["rome"]["speed"])

    def test_frozen_snapshot_seed_recovers_legacy_davis_cup_after_history_was_overwritten(self):
        for year in range(2016, 2025):
            previous = {
                "season_sources": {str(year): "Jeff Sackmann ATP archive"},
                "seasons": {str(year): {}},
            }
            merged, source, retained = compute_speed.preserve_validated_davis_cup_history(
                year,
                {},
                "Jeff Sackmann ATP archive",
                previous,
                current_year=2026,
            )
            self.assertEqual(["daviscup"], retained, f"legacy Davis Cup {year} was not restored")
            self.assertEqual("Jeff Sackmann ATP archive", source)
            self.assertGreater(merged["daviscup"]["matches"], 0)
            diagnostics = merged["daviscup"]["calculationDiagnostics"]
            self.assertEqual("legacy_frozen", diagnostics["chronologySnapshotStatus"])
            self.assertIn("not recomputed under strict whole-event dates", diagnostics["chronologySnapshotNote"])

    def test_published_historical_davis_cup_reading_is_preserved_as_frozen_legacy_snapshot(self):
        previous = {
            "season_sources": {"2024": "Jeff Sackmann ATP archive"},
            "seasons": {
                "2024": {
                    "daviscup": {
                        "speed": 1.087,
                        "matches": 212,
                        "adjustedServerSides": 424,
                        "calculationDiagnostics": {
                            "chronologyRule": "legacy_max_event_window_by_source_level",
                        },
                    },
                    "daviscupfinal8": {
                        "speed": 1.20,
                        "matches": 8,
                        "adjustedServerSides": 16,
                    },
                },
            },
        }
        freshly_recalculated = {
            "rome": {"speed": 1.30, "matches": 31, "adjustedServerSides": 62},
            "daviscup": {"speed": 1.11, "matches": 200, "adjustedServerSides": 400},
        }

        merged, source, retained = compute_speed.preserve_validated_davis_cup_history(
            2024,
            freshly_recalculated,
            "Jeff Sackmann ATP archive",
            previous,
            current_year=2026,
        )

        self.assertEqual(["daviscup"], retained)
        self.assertEqual("Jeff Sackmann ATP archive", source)
        self.assertEqual(1.30, merged["rome"]["speed"])
        # The compact seed contains the last published 2024 target. Neither an old
        # speed_history row nor a new archive reconstruction can replace it.
        self.assertEqual(0.864, merged["daviscup"]["speed"])
        self.assertEqual(160, merged["daviscup"]["matches"])
        self.assertNotIn("daviscupfinal8", merged)
        diagnostics = merged["daviscup"]["calculationDiagnostics"]
        self.assertEqual("legacy_frozen", diagnostics["chronologySnapshotStatus"])
        self.assertNotIn("sideDiagnostics", diagnostics)
        self.assertIn("not recomputed under strict whole-event dates", diagnostics["chronologySnapshotNote"])

    def test_new_archive_recalculation_cannot_replace_frozen_historical_davis_cup_seed(self):
        previous = {
            "season_sources": {"2024": "Jeff Sackmann ATP archive"},
            "seasons": {
                "2024": {
                    "daviscup": {"speed": 1.087, "matches": 212, "adjustedServerSides": 424},
                },
            },
        }
        freshly_recalculated = {
            "daviscup": {"speed": 1.11, "matches": 200, "adjustedServerSides": 400},
        }
        merged, _, retained = compute_speed.preserve_validated_davis_cup_history(
            2024,
            freshly_recalculated,
            "Jeff Sackmann ATP archive",
            previous,
            current_year=2026,
        )
        self.assertEqual(["daviscup"], retained)
        self.assertEqual(0.864, merged["daviscup"]["speed"])
        self.assertEqual("legacy_frozen", merged["daviscup"]["calculationDiagnostics"]["chronologySnapshotStatus"])

    def test_davis_cup_phase_history_is_not_retained_without_a_validated_source_audit(self):
        tml = "TennisMyLife ATP Match Database + ongoing_tourneys.csv"
        previous = {
            "season_sources": {"2026": tml},
            "davis_cup_coverage": {
                "2026": {"source": tml, "validatedSource": False},
            },
            "seasons": {
                "2026": {
                    "daviscup": {"speed": 1.10, "matches": 20, "adjustedServerSides": 40},
                    "daviscupfinal8": {"speed": 1.20, "matches": 6, "adjustedServerSides": 12},
                },
            },
        }
        current = {"rome": {"speed": 1.30, "matches": 31, "adjustedServerSides": 62}}

        merged, source, retained = compute_speed.preserve_validated_davis_cup_history(
            2026, current, "Jeff Sackmann ATP archive", previous, current_year=2027,
        )

        self.assertEqual([], retained)
        self.assertNotIn("daviscup", merged)
        self.assertNotIn("daviscupfinal8", merged)
        self.assertEqual("Jeff Sackmann ATP archive", source)

    def test_current_year_tml_refresh_always_supersedes_old_davis_cup_snapshot(self):
        tml = "TennisMyLife ATP Match Database + ongoing_tourneys.csv"
        previous = {
            "season_sources": {"2026": tml},
            "davis_cup_coverage": {
                "2026": {"source": tml, "validatedSource": True},
            },
            "seasons": {
                "2026": {
                    "daviscup": {"speed": 1.10, "matches": 20, "adjustedServerSides": 40},
                    "daviscupfinal8": {"speed": 1.20, "matches": 6, "adjustedServerSides": 12},
                },
            },
        }
        current = {"daviscup": {"speed": 1.17, "matches": 150, "adjustedServerSides": 300}}

        merged, source, retained = compute_speed.preserve_validated_davis_cup_history(
            2026, current, tml, previous, current_year=2026,
        )

        self.assertEqual([], retained)
        self.assertEqual(tml, source)
        self.assertNotIn("daviscupfinal8", merged)
        self.assertEqual(1.17, merged["daviscup"]["speed"])

    def test_davis_cup_tie_labels_are_grouped_into_one_target_event(self):
        self.assertEqual("daviscup", compute_speed.tournament_id("Davis Cup Finals RR: FRA vs JPN"))
        self.assertEqual("daviscup", compute_speed.tournament_id("Davis Cup WG1 PO: CHN vs POR"))
        self.assertEqual("daviscupfinal8", compute_speed._row_tournament_id({
            "tourney_name": "Davis Cup Finals QF: CZE vs CAN",
            "tourney_id": "2026-M-DC-2026-FLS-M-CZE-CAN-01",
        }))
        self.assertEqual("daviscup", compute_speed._row_tournament_id({
            "tourney_name": "Davis Cup WG2: TIE A",
            "tourney_id": "2026-M-DC-WG2-M-TIE-A-01",
        }))
        self.assertIn("daviscup", compute_speed.CALC_TARGET_ONLY_EVENT_IDS)
        self.assertIn("daviscupfinal8", compute_speed.CALC_TARGET_ONLY_EVENT_IDS)

    def test_davis_cup_rows_are_valid_targets_but_never_profile_training(self):
        davis = {
            "tourney_level": "D", "tourney_name": "Davis Cup Finals F: ITA vs ESP",
            "winner_id": "1", "loser_id": "2",
            "w_svpt": "70", "l_svpt": "65", "w_ace": "8", "l_ace": "4",
        }
        atp = {
            "tourney_level": "250", "tourney_name": "Dallas",
            "winner_id": "3", "loser_id": "4",
            "w_svpt": "70", "l_svpt": "65", "w_ace": "8", "l_ace": "4",
        }
        final8 = {
            **davis,
            "tourney_name": "Davis Cup Finals QF: CZE vs CAN",
            "tourney_id": "2026-M-DC-2026-FLS-M-CZE-CAN-01",
        }
        valid = compute_speed.valid_rows([davis, final8, atp])
        self.assertEqual(3, len(valid))
        self.assertEqual([atp], compute_speed.calculation_eligible_rows(valid))
        self.assertIn("daviscup", compute_speed.CALC_TARGET_ONLY_EVENT_IDS)
        self.assertIn("daviscupfinal8", compute_speed.CALC_TARGET_ONLY_EVENT_IDS)

    def test_davis_cup_diagnostic_ids_do_not_collide_when_tie_match_numbers_repeat(self):
        rows = [
            {
                "tourney_level": "D", "tourney_name": "Davis Cup WG1: FRA vs JPN",
                "match_num": "1", "winner_id": "1", "loser_id": "2",
                "winner_name": "Server", "loser_name": "Returner",
                "w_svpt": "70", "l_svpt": "70", "w_ace": "15", "l_ace": "1",
            },
            {
                "tourney_level": "D", "tourney_name": "Davis Cup Finals: FRA vs JPN",
                "match_num": "1", "winner_id": "1", "loser_id": "2",
                "winner_name": "Server", "loser_name": "Returner",
                "w_svpt": "70", "l_svpt": "70", "w_ace": "1", "l_ace": "15",
            },
        ]
        diagnostics = compute_speed.event_side_diagnostics(rows, profiles={}, tour_rate=0.05)
        self.assertEqual({"dc001", "dc002"}, {
            side["matchId"] for side in diagnostics["sideDiagnostics"]
        })
        self.assertEqual(4, len(diagnostics["sideDiagnostics"]))

    def test_calculation_archive_starts_with_the_first_supported_season(self):
        self.assertEqual(1991, compute_speed.YEARS.start)

    def test_event_side_diagnostics_retain_high_and_low_matchups_and_full_denominators(self):
        rows = [{
            "winner_id": "p1", "winner_name": "Server One",
            "loser_id": "p2", "loser_name": "Returner Two",
            "w_svpt": "100", "l_svpt": "90", "w_ace": "8", "l_ace": "3",
            "match_num": "17",
        }]
        profiles = {
            "p1": {
                "serve_rate": 0.10, "serve_rate_source": "career-history-surface-shrunk",
                "concede_rate": 0.08, "concede_rate_source": "career-history-surface-shrunk",
            },
            "p2": {
                "serve_rate": 0.09, "serve_rate_source": "career-history-surface-shrunk",
                "concede_rate": 0.08, "concede_rate_source": "career-history-surface-shrunk",
            },
        }
        result = compute_speed.event_side_diagnostics(rows, profiles, 0.08)
        self.assertEqual(2, result["totalServerSides"])
        self.assertEqual(11, result["aces"])
        self.assertEqual(190, result["totalServicePoints"])
        self.assertEqual(2, len(result["sideDiagnostics"]))
        self.assertEqual(2, result["serverProfilesMatched"])
        self.assertEqual(2, result["returnerProfilesMatched"])
        self.assertEqual(0, result["serverProfilesFallback"])
        self.assertEqual(0, result["returnerProfilesFallback"])
        self.assertTrue(all(item["matchId"] == "m017" for item in result["sideDiagnostics"]))
        self.assertEqual(
            {"Server One", "Returner Two"},
            {item["server"] for item in result["sideDiagnostics"]} |
            {item["returner"] for item in result["sideDiagnostics"]},
        )
        for item in result["sideDiagnostics"]:
            expected = compute_speed.expected_calibrated_aces(
                item["serveRate"], item["returnerConcedeRate"], 0.08, item["servicePoints"]
            )
            self.assertAlmostEqual(max(expected, compute_speed.EXPECTED_ACES_FLOOR), item["expectedAces"])
            self.assertAlmostEqual(item["actualAces"] / item["expectedAces"], item["actualExpectedRatio"])


class BuildLiveProfilesTests(unittest.TestCase):
    def test_same_season_conflicting_player_ids_are_excluded_as_ambiguous(self):
        first = profile("id-a", "Alex Molcan", serve_rate=0.08, concede_rate=0.06,
                        concede_rate_source="surface-qualified")
        second = profile("id-b", "Alex Molčan", serve_rate=0.12, concede_rate=0.09,
                         concede_rate_source="surface-qualified")
        for item in (first, second):
            item.update({
                "serve_rate_season": 2026,
                "concede_rate_season": 2026,
                "serve_rate_source": "current-season-qualified",
                "serve_rate_sample_matches": 8,
                "serve_rate_sample_points": 500,
                "concede_service_points": 500,
            })

        deduped, diagnostics = compute_speed.dedupe_live_profiles_with_diagnostics([first, second])

        self.assertEqual([], deduped)
        self.assertEqual(1, diagnostics["ambiguousNameCollisionsExcluded"])
        self.assertEqual(1, diagnostics["duplicateNameRecordsCollapsed"])

    def test_older_duplicate_id_does_not_override_newer_current_profile(self):
        older = profile("old-id", "Martin Landaluce", serve_rate=0.0733, concede_rate=0.0232)
        older.update({
            "serve_rate_season": 2022,
            "serve_rate_source": "prior-season-shrunk",
            "serve_rate_sample_matches": 1,
            "serve_rate_sample_points": 63,
            "concede_rate_season": 2022,
            "concede_rate_source": "pooled-fallback",
        })
        current = profile("current-id", "Martin Landaluce", serve_rate=0.0609, concede_rate=0.0699)
        current.update({
            "serve_rate_season": 2026,
            "serve_rate_source": "current-season-qualified",
            "serve_rate_sample_matches": 11,
            "serve_rate_sample_points": 812,
            "concede_rate_season": 2026,
            "concede_rate_source": "surface-qualified",
            "concede_service_points": 812,
        })

        deduped = compute_speed.dedupe_live_profiles([older, current])

        self.assertEqual(1, len(deduped))
        self.assertEqual("current-season-qualified", deduped[0]["serve_rate_source"])
        self.assertEqual(0.0609, deduped[0]["serve_rate"])
        self.assertEqual(0.0699, deduped[0]["concede_rate"])

    def test_tml_cache_requires_recent_successful_fetch_manifest(self):
        now = datetime(2026, 11, 8, 12, 0, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as directory:
            csv_path = Path(directory) / "tml.csv"
            metadata_path = Path(str(csv_path) + ".meta.json")
            payload = b"tourney_id,w_svpt\n123,75\n"
            csv_path.write_bytes(payload)
            manifest = {
                "fetchedAtUtc": (now - timedelta(days=3)).isoformat(),
                "bytes": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest(),
            }

            self.assertFalse(compute_speed.tml_cache_is_fresh(metadata_path, now=now))

            metadata_path.write_text(json.dumps(manifest), encoding="utf-8")
            self.assertTrue(compute_speed.tml_cache_is_fresh(metadata_path, now=now))

            expired = dict(manifest)
            expired["fetchedAtUtc"] = (now - timedelta(days=8)).isoformat()
            metadata_path.write_text(json.dumps(expired), encoding="utf-8")
            self.assertFalse(compute_speed.tml_cache_is_fresh(metadata_path, now=now))

            metadata_path.write_text(json.dumps(manifest), encoding="utf-8")
            csv_path.write_bytes(payload + b"tampered")
            self.assertFalse(compute_speed.tml_cache_is_fresh(metadata_path, now=now))


    def test_preserves_qualified_current_profiles_and_backfills_prior_season_profiles(self):
        current = {
            "p1": profile(
                "p1", "Current Qualified", serve_rate=0.11,
                clay_aces=10, clay_points=100, clay_matches=4, serve_matches=4,
            ),
            "p2": profile(
                "p2", "Prior Season", serve_rate=None,
                clay_aces=6, clay_points=100, clay_matches=2,
            ),
            "p3": profile(
                "p3", "Low Sample", serve_rate=None,
                hard_grass_aces=5, hard_grass_points=70, hard_grass_matches=1,
            ),
            "p4": profile("p4", "No Current Serve Data", serve_rate=None),
        }
        prior = {
            "p2": profile(
                "p2", "Prior Season", serve_rate=0.095,
                clay_aces=20, clay_points=200, clay_matches=5, serve_matches=5,
            ),
            "p5": profile(
                "p5", "Historical Only", serve_rate=0.10,
                clay_aces=12, clay_points=120, clay_matches=4, serve_matches=4,
            ),
            "p6": profile(
                "p6", "Historical Low Sample", serve_rate=None,
                hard_grass_aces=2, hard_grass_points=45, hard_grass_matches=1,
            ),
        }

        def fake_load(year):
            return [{"year": year}]

        def fake_player_rates(rows):
            return prior if rows[0]["year"] == 2025 else {}

        compute_speed._PROFILE_YEAR_CACHE.clear()
        with patch.object(compute_speed, "load", side_effect=fake_load), \
             patch.object(compute_speed, "valid_rows", side_effect=lambda rows: rows), \
             patch.object(compute_speed, "player_rates", side_effect=fake_player_rates):
            live = compute_speed.build_live_profiles(2026, current)

        self.assertEqual(0.11, live["p1"]["serve_rate"])
        self.assertEqual("current-season-qualified", live["p1"]["serve_rate_source"])
        self.assertEqual(2026, live["p1"]["serve_rate_season"])

        self.assertIsNotNone(live["p2"]["serve_rate"])
        self.assertEqual("career-history-surface-shrunk", live["p2"]["serve_rate_source"])
        self.assertGreaterEqual(live["p2"]["serve_rate_sample_matches"], 7)
        self.assertEqual(2026, live["p2"]["serve_rate_season"])

        self.assertIsNotNone(live["p3"]["serve_rate"])
        self.assertGreaterEqual(live["p3"]["serve_rate"], 0.0)
        self.assertLessEqual(live["p3"]["serve_rate"], 1.0)
        self.assertEqual("career-history-pooled-shrunk", live["p3"]["serve_rate_source"])
        self.assertEqual(2026, live["p3"]["serve_rate_season"])
        self.assertEqual(150.0, live["p3"]["serve_rate_prior_points"])

        self.assertIsNotNone(live["p5"]["serve_rate"])
        self.assertEqual("career-history-surface-shrunk", live["p5"]["serve_rate_source"])
        self.assertEqual(2025, live["p5"]["serve_rate_season"])

        self.assertIsNotNone(live["p6"]["serve_rate"])
        self.assertEqual("career-history-pooled-shrunk", live["p6"]["serve_rate_source"])
        self.assertEqual(2025, live["p6"]["serve_rate_season"])

        # Never manufacture a rate if the archive contains no serve-side sample at all.
        self.assertIsNone(live["p4"]["serve_rate"])
        self.assertIsNone(live["p4"]["serve_rate_source"])

    def test_backfills_all_prior_archive_seasons_since_1991(self):
        current = {
            "p1": profile("p1", "Current", serve_rate=None, clay_aces=1, clay_points=20, clay_matches=1),
        }
        visited = []

        def fake_load(year):
            visited.append(year)
            return [{"year": year}]

        def fake_player_rates(rows):
            return {}

        compute_speed._PROFILE_YEAR_CACHE.clear()
        with patch.object(compute_speed, "load", side_effect=fake_load), \
             patch.object(compute_speed, "valid_rows", side_effect=lambda rows: rows), \
             patch.object(compute_speed, "player_rates", side_effect=fake_player_rates):
            compute_speed.build_live_profiles(2026, current)

        self.assertEqual(list(range(2025, 1990, -1)), visited)


    def test_crosswalks_current_alphanumeric_atp_id_to_historical_numeric_id_by_unique_name(self):
        current = {
            "TFRI": profile("TFRI", "Taylor Fritz", serve_rate=None, concede_rate=None),
        }
        prior = {
            "126203": profile(
                "126203", "Taylor Fritz", serve_rate=None, concede_rate=None,
                clay_aces=10, clay_points=100, clay_matches=4, serve_matches=4,
                pooled_serve_aces=10, pooled_serve_points=100, pooled_serve_matches=4,
                pooled_return_aces=8, pooled_return_points=100, pooled_return_matches=4,
            ),
        }

        def fake_load(year):
            return [{"year": year}]

        def fake_player_rates(rows):
            return prior if rows[0]["year"] == 2025 else {}

        compute_speed._PROFILE_YEAR_CACHE.clear()
        with patch.object(compute_speed, "load", side_effect=fake_load), \
             patch.object(compute_speed, "valid_rows", side_effect=lambda rows: rows), \
             patch.object(compute_speed, "player_rates", side_effect=fake_player_rates):
            live = compute_speed.build_live_profiles(2026, current)

        self.assertIn("TFRI", live)
        self.assertNotIn("126203", live)
        self.assertIsNotNone(live["TFRI"]["serve_rate"])
        self.assertEqual("career-history-surface-shrunk", live["TFRI"]["serve_rate_source"])
        self.assertEqual("career-history-pooled-shrunk", live["TFRI"]["concede_rate_source"])

    def test_ambiguous_historical_full_name_is_not_crosswalked(self):
        current = {
            "TFRI": profile("TFRI", "Taylor Fritz", serve_rate=None, concede_rate=None),
        }
        duplicate = {
            "126203": profile(
                "126203", "Taylor Fritz", clay_aces=10, clay_points=100, clay_matches=4,
                serve_matches=4, pooled_serve_aces=10, pooled_serve_points=100,
                pooled_serve_matches=4,
            ),
            "999999": profile(
                "999999", "Taylor Fritz", clay_aces=15, clay_points=100, clay_matches=4,
                serve_matches=4, pooled_serve_aces=15, pooled_serve_points=100,
                pooled_serve_matches=4,
            ),
        }

        def fake_load(year):
            return [{"year": year}]

        def fake_player_rates(rows):
            return duplicate if rows[0]["year"] == 2025 else {}

        compute_speed._PROFILE_YEAR_CACHE.clear()
        with patch.object(compute_speed, "load", side_effect=fake_load), \
             patch.object(compute_speed, "valid_rows", side_effect=lambda rows: rows), \
             patch.object(compute_speed, "player_rates", side_effect=fake_player_rates):
            live = compute_speed.build_live_profiles(2026, current)

        self.assertIsNone(live["TFRI"]["serve_rate"])

    def test_unseen_event_players_receive_transparent_tour_average_prior(self):
        rows = [{
            "winner_id": "TFRI",
            "winner_name": "Taylor Fritz",
            "loser_id": "NEW1",
            "loser_name": "Unknown Debutant",
            "w_svpt": 80,
            "l_svpt": 82,
        }]
        profiles = {
            "126203": {
                "id": "126203", "name": "Taylor Fritz",
                "serve_rate": 0.13, "concede_rate": 0.08,
                "serve_rate_source": "career-history-surface-shrunk",
                "concede_rate_source": "career-history-pooled-shrunk",
            },
        }
        coverage = compute_speed.ensure_event_profiles(rows, profiles, 0.08)

        self.assertEqual(0.13, profiles["TFRI"]["serve_rate"])
        self.assertEqual("career-history-surface-shrunk", profiles["TFRI"]["serve_rate_source"])
        self.assertEqual(0.08, profiles["NEW1"]["concede_rate"])
        self.assertEqual("tour-average-prior-only", profiles["NEW1"]["concede_rate_source"])
        self.assertEqual(1, coverage["tour_prior_returner_profiles"])
        self.assertEqual(2, coverage["tour_prior_sides"])

    def test_counts_every_side_that_uses_a_reused_neutral_profile(self):
        rows = [
            {
                "winner_id": "known", "winner_name": "Known Player",
                "loser_id": "debut", "loser_name": "Debut Player",
                "w_svpt": 80, "l_svpt": 82, "w_ace": 8, "l_ace": 7,
            },
            {
                "winner_id": "known", "winner_name": "Known Player",
                "loser_id": "debut", "loser_name": "Debut Player",
                "w_svpt": 81, "l_svpt": 83, "w_ace": 8, "l_ace": 7,
            },
        ]
        profiles = {
            "known": {
                "id": "known", "name": "Known Player",
                "serve_rate": 0.10, "concede_rate": 0.08,
                "serve_rate_source": "career-history-surface-shrunk",
                "concede_rate_source": "career-history-pooled-shrunk",
            },
        }

        coverage = compute_speed.ensure_event_profiles(rows, profiles, 0.08)

        # The debut player is the server once and the returner once per match.
        # Count all four side uses, but retain one fallback assignment per role.
        self.assertEqual(4, coverage["tour_prior_sides"])
        self.assertEqual(2, coverage["tour_prior_server_side_uses"])
        self.assertEqual(2, coverage["tour_prior_returner_side_uses"])
        self.assertEqual(1, coverage["tour_prior_server_profiles"])
        self.assertEqual(1, coverage["tour_prior_returner_profiles"])
        self.assertEqual(1, coverage["missing_server_profile_before_fallback"])
        self.assertEqual(1, coverage["missing_returner_profile_before_fallback"])
        self.assertEqual(2, len(coverage["tour_prior_fallback_details"]))

    def test_tour_average_rate_is_computed_from_all_usable_service_points(self):
        rows = [
            {"w_ace": 6, "l_ace": 6, "w_svpt": 80, "l_svpt": 80},
            {"w_ace": 3, "l_ace": 3, "w_svpt": 40, "l_svpt": 40},
        ]
        self.assertAlmostEqual(18 / 240, compute_speed.tour_average_ace_rate(rows), places=12)

class ExpectedAceCalibrationTests(unittest.TestCase):
    def test_average_server_and_returner_expect_tour_average_ace_rate(self):
        expected = compute_speed.expected_calibrated_aces(
            serve_rate=0.08,
            concede_rate=0.08,
            tour_rate=0.08,
            service_points=75,
        )
        self.assertAlmostEqual(6.0, expected, places=12)

    def test_calibration_accounts_for_server_returner_and_tour_tendencies(self):
        average = compute_speed.expected_calibrated_aces(0.08, 0.08, 0.08, 75)
        stronger_server = compute_speed.expected_calibrated_aces(0.15, 0.08, 0.08, 75)
        stronger_returner = compute_speed.expected_calibrated_aces(0.08, 0.15, 0.08, 75)
        faster_tour = compute_speed.expected_calibrated_aces(0.08, 0.08, 0.12, 75)

        self.assertGreater(stronger_server, average)
        self.assertGreater(stronger_returner, average)
        self.assertLess(faster_tour, average)

    def test_invalid_endpoint_rates_are_not_calibrated(self):
        self.assertEqual(0.0, compute_speed.expected_calibrated_aces(0.0, 0.08, 0.08, 75))
        self.assertEqual(0.0, compute_speed.expected_calibrated_aces(0.08, 0.08, 1.0, 75))


class EventRawScoresCoverageTests(unittest.TestCase):
    def test_united_cup_is_mapped_and_eligible_archive_matches_are_rated(self):
        rows = [
            {
                "tourney_name": "United Cup",
                "winner_id": "p1",
                "loser_id": "p2",
                "w_svpt": 80,
                "l_svpt": 82,
                "w_ace": 6,
                "l_ace": 6,
                "surface": "Hard",
            }
            for _ in range(10)
        ]
        profiles = {
            "p1": {"serve_rate": 0.08, "concede_rate": 0.08},
            "p2": {"serve_rate": 0.08, "concede_rate": 0.08},
        }

        raw, _, _, matches = compute_speed.event_raw_scores(
            rows, profiles, tour_rate=0.08
        )

        self.assertIn("unitedcup", raw)
        self.assertEqual(10, matches["unitedcup"])

    def test_includes_valid_positive_expected_aces_below_the_old_half_ace_floor(self):
        # Ten matches produce twenty server sides. Against an 8% tour baseline, each
        # side expects far fewer than half an ace, but the expected value is positive.
        rows = [
            {
                "tourney_name": "Paris Masters",
                "winner_id": "p1",
                "loser_id": "p2",
                "w_svpt": 80,
                "l_svpt": 82,
                "w_ace": 1,
                "l_ace": 1,
                "surface": "Hard",
            }
            for _ in range(10)
        ]
        profiles = {
            "p1": {"serve_rate": 0.01, "concede_rate": 0.01},
            "p2": {"serve_rate": 0.01, "concede_rate": 0.01},
        }

        raw, _, _, matches = compute_speed.event_raw_scores(rows, profiles, tour_rate=0.08)

        expected = compute_speed.expected_calibrated_aces(0.01, 0.01, 0.08, 80)
        self.assertGreater(expected, 0.0)
        self.assertLess(expected, 0.5)
        self.assertIn("paris", raw)
        self.assertEqual(10, matches["paris"])
        self.assertAlmostEqual(1.0 / compute_speed.EXPECTED_ACES_FLOOR, raw["paris"], places=9)


    def test_event_raw_scores_defaults_to_the_actual_season_tour_rate(self):
        rows = [
            {
                "tourney_name": "Paris Masters",
                "winner_id": "p1",
                "loser_id": "p2",
                "w_svpt": 80,
                "l_svpt": 80,
                "w_ace": 6,
                "l_ace": 6,
                "surface": "Hard",
            }
            for _ in range(10)
        ]
        profiles = {
            "p1": {"serve_rate": 0.075, "concede_rate": 0.075},
            "p2": {"serve_rate": 0.075, "concede_rate": 0.075},
        }

        raw, _, _, _ = compute_speed.event_raw_scores(rows, profiles)

        # 12 aces / 160 points = 7.5%; an average pair therefore expects 6 aces
        # from 80 service points, making the actual/expected event mean exactly 1.00.
        self.assertAlmostEqual(1.0, raw["paris"], places=12)



class PlayerRateEligibilityTests(unittest.TestCase):
    @staticmethod
    def rows(surface_counts):
        rows = []
        index = 0
        for surface, match_count, aces_per_match in surface_counts:
            for _ in range(match_count):
                index += 1
                rows.append({
                    "tourney_name": "Sample Event",
                    "surface": surface,
                    "winner_id": "player",
                    "winner_name": "Sample Player",
                    "loser_id": f"opponent-{index}",
                    "loser_name": f"Opponent {index}",
                    "w_svpt": 100,
                    "l_svpt": 100,
                    "w_ace": aces_per_match,
                    "l_ace": 8,
                })
        return rows

    def test_qualified_clay_profile_survives_one_or_two_hard_grass_matches(self):
        rows = self.rows([("Clay", 3, 10), ("Hard", 2, 30)])
        player = compute_speed.player_rates(rows)["player"]

        expected = (30.0 + 150.0 * 0.09) / 450.0
        self.assertAlmostEqual(expected, player["serve_rate"])
        self.assertEqual(150.0, player["serve_rate_prior_points"])
        self.assertEqual(3, player["serve_matches"])
        self.assertEqual(300.0, player["serve_service_points"])
        self.assertEqual(3, player["clay_matches"])
        self.assertEqual(2, player["hard_grass_matches"])

    def test_qualified_hard_grass_profile_survives_one_or_two_clay_matches(self):
        rows = self.rows([("Clay", 2, 30), ("Hard", 3, 20)])
        player = compute_speed.player_rates(rows)["player"]

        expected = (60.0 + 150.0 * 0.14) / 450.0
        self.assertAlmostEqual(expected, player["serve_rate"])
        self.assertEqual(150.0, player["serve_rate_prior_points"])
        self.assertEqual(3, player["serve_matches"])
        self.assertEqual(300.0, player["serve_service_points"])

    def test_both_qualified_surfaces_keep_the_historical_weighted_blend(self):
        rows = self.rows([("Clay", 3, 10), ("Hard", 3, 20)])
        player = compute_speed.player_rates(rows)["player"]

        clay = (30.0 + 150.0 * 0.09) / 450.0
        hard = (60.0 + 150.0 * 0.14) / 450.0
        self.assertAlmostEqual((1 / 3) * clay + (2 / 3) * hard, player["serve_rate"])
        self.assertEqual(150.0, player["serve_rate_prior_points"])
        self.assertEqual(6, player["serve_matches"])
        self.assertEqual(600.0, player["serve_service_points"])



class SpecialFormatEventEligibilityTests(unittest.TestCase):
    def test_next_gen_format_is_excluded_from_calc_population(self):
        rows = [
            {
                "tourney_name": event,
                "tourney_level": "F",
                "surface": "Hard",
                "winner_id": "p1",
                "loser_id": "p2",
                "w_svpt": "60",
                "l_svpt": "65",
                "w_ace": "8",
                "l_ace": "7",
            }
            for event in (
                "Next Gen Finals",
                "Next Gen ATP Finals",
                "Next Generation ATP Finals",
            )
        ]
        self.assertEqual(3, len(compute_speed.valid_rows(rows)))
        self.assertEqual([], compute_speed.calculation_eligible_rows(compute_speed.valid_rows(rows)))

    def test_standard_atp_events_remain_in_calc_population(self):
        rows = [{
            "tourney_name": "Marseille",
            "tourney_level": "A",
            "surface": "Hard",
            "winner_id": "p1",
            "loser_id": "p2",
            "w_svpt": "60",
            "l_svpt": "65",
            "w_ace": "8",
            "l_ace": "7",
        }]
        eligible = compute_speed.calculation_eligible_rows(compute_speed.valid_rows(rows))
        self.assertEqual(["Marseille"], [row["tourney_name"] for row in eligible])


class CurrentSeasonSourceTests(unittest.TestCase):
    def test_tml_atp_250_and_500_levels_are_eligible(self):
        row = {
            "tourney_level": "250",
            "w_svpt": "80",
            "l_svpt": "82",
            "w_ace": "6",
            "l_ace": "6",
            "winner_id": "p1",
            "loser_id": "p2",
        }
        row_500 = dict(row, tourney_level="500")

        self.assertEqual(2, len(compute_speed.valid_rows([row, row_500])))

    def test_tml_event_aliases_are_mapped(self):
        self.assertEqual("montecarlo", compute_speed.NAMES["Monte Carlo"])
        self.assertEqual("cincinnati", compute_speed.NAMES["Cincinnati"])
        self.assertEqual("shanghai", compute_speed.NAMES["Shanghai"])
        self.assertEqual("shertogenbosch", compute_speed.NAMES["'s-Hertogenbosch"])
        self.assertEqual("lavercup", compute_speed.NAMES["Laver Cup"])
        self.assertEqual("marseille", compute_speed.NAMES["Marseille"])
        self.assertEqual("marseille", compute_speed.NAMES["Open 13 Provence"])
        self.assertEqual("stockholm", compute_speed.NAMES["Stockholm"])
        self.assertEqual("stockholm", compute_speed.NAMES["Stockholm Open"])
        self.assertEqual("nextgen", compute_speed.NAMES["Next Gen Finals"])
        self.assertEqual("nextgen", compute_speed.NAMES["Next Gen ATP Finals"])
        self.assertEqual("nextgen", compute_speed.NAMES["Next Generation ATP Finals"])
        self.assertEqual("adelaide", compute_speed.tournament_id("Adelaide International"))
        self.assertEqual("adelaide", compute_speed.tournament_id("ADELAIDE INTERNATIONAL"))
        self.assertEqual("rio", compute_speed.tournament_id("Rio Open"))
        self.assertEqual("rio", compute_speed.tournament_id("RIO OPEN"))

    def test_2025_archive_levels_and_serve_stats_are_accepted_for_missing_events(self):
        rows = []
        for event, level in (
            ("Marseille", "A"),
            ("Stockholm", "A"),
            ("Next Gen Finals", "F"),
        ):
            rows.append({
                "tourney_name": event,
                "tourney_level": level,
                "surface": "Hard",
                "winner_id": "p1",
                "loser_id": "p2",
                "w_svpt": "100",
                "l_svpt": "100",
                "w_ace": "8",
                "l_ace": "7",
            })
        valid = compute_speed.valid_rows(rows)
        self.assertEqual(3, len(valid))
        self.assertEqual(
            {"marseille", "stockholm", "nextgen"},
            {compute_speed.NAMES[row["tourney_name"]] for row in valid},
        )


class SurfaceMatchedReturnerProfileTests(unittest.TestCase):
    @staticmethod
    def rows(surface_counts):
        rows = []
        index = 0
        for surface, match_count, opponent_ace_rate in surface_counts:
            for _ in range(match_count):
                index += 1
                rows.append({
                    "tourney_name": "Returner Profile Test",
                    "surface": surface,
                    "winner_id": "returner",
                    "winner_name": "Returner",
                    "loser_id": f"server-{index}",
                    "loser_name": f"Server {index}",
                    "w_svpt": 100,
                    "l_svpt": 100,
                    "w_ace": 8,
                    "l_ace": int(opponent_ace_rate * 100),
                })
        return rows

    def test_returner_profile_uses_same_clay_hard_grass_weighting_as_server(self):
        rows = self.rows([("Clay", 3, 0.10), ("Hard", 3, 0.20)])
        player = compute_speed.player_rates(rows)["returner"]

        clay = (30.0 + 150.0 * 0.09) / 450.0
        hard = (60.0 + 150.0 * 0.14) / 450.0
        self.assertAlmostEqual((1 / 3) * clay + (2 / 3) * hard, player["concede_rate"])
        self.assertAlmostEqual(0.15, player["pooled_concede_rate"])
        self.assertEqual(150.0, player["concede_rate_prior_points"])
        self.assertEqual("surface-qualified", player["concede_rate_source"])
        self.assertEqual(6, player["concede_matches"])
        self.assertEqual(600.0, player["concede_service_points"])

    def test_qualified_returner_surface_survives_small_secondary_surface_sample(self):
        rows = self.rows([("Clay", 3, 0.10), ("Hard", 2, 0.20)])
        player = compute_speed.player_rates(rows)["returner"]

        self.assertAlmostEqual((30.0 + 150.0 * 0.09) / 450.0, player["concede_rate"])
        self.assertAlmostEqual(0.14, player["pooled_concede_rate"])
        self.assertEqual("surface-qualified", player["concede_rate_source"])
        self.assertEqual(3, player["concede_matches"])
        self.assertEqual(300.0, player["concede_service_points"])

    def test_returner_profile_falls_back_to_pooled_rate_if_no_surface_qualifies(self):
        rows = self.rows([("Clay", 2, 0.10), ("Hard", 2, 0.20)])
        player = compute_speed.player_rates(rows)["returner"]

        self.assertAlmostEqual((60.0 + 150.0 * 0.115) / 550.0, player["concede_rate"])
        self.assertAlmostEqual(0.15, player["pooled_concede_rate"])
        self.assertEqual("pooled-fallback", player["concede_rate_source"])
        self.assertEqual(4, player["concede_matches"])
        self.assertEqual(400.0, player["concede_service_points"])
        self.assertEqual(150.0, player["concede_rate_prior_points"])

    def test_live_baseline_prefers_a_prior_surface_qualified_returner_over_current_pooled_fallback(self):
        current = {
            "player": profile(
                "player", "Player", serve_rate=0.10, concede_rate=0.07,
                concede_rate_source="pooled-fallback",
                clay_aces=15, clay_points=150, clay_matches=3, serve_matches=3,
                concede_matches=2, concede_service_points=200,
            )
        }
        prior = {
            "player": profile(
                "player", "Player", serve_rate=0.09, concede_rate=0.14,
                concede_rate_source="surface-qualified",
                concede_matches=4, concede_service_points=200,
                clay_aces=20, clay_points=200, clay_matches=4,
                clay_return_aces=28, clay_return_points=200, clay_return_matches=4,
            )
        }

        def fake_load(year):
            return [{"year": year}]

        def fake_player_rates(rows):
            return prior if rows[0]["year"] == 2025 else {}

        compute_speed._PROFILE_YEAR_CACHE.clear()
        with patch.object(compute_speed, "load", side_effect=fake_load), \
             patch.object(compute_speed, "valid_rows", side_effect=lambda rows: rows), \
             patch.object(compute_speed, "player_rates", side_effect=fake_player_rates):
            live = compute_speed.build_live_profiles(2026, current)

        self.assertAlmostEqual(0.10, live["player"]["serve_rate"])
        expected_history_return_rate = (
            (28.0 * 0.9) + 150.0 * ((15.0 + 20.0 * 0.9) / (150.0 + 200.0 * 0.9))
        ) / (200.0 * 0.9 + 150.0)
        self.assertAlmostEqual(expected_history_return_rate, live["player"]["concede_rate"])
        self.assertEqual("career-history-surface-shrunk", live["player"]["concede_rate_source"])
        self.assertEqual(2026, live["player"]["concede_rate_season"])
        self.assertEqual(4, live["player"]["concede_matches"])


class ReturnerProfileDedupeTests(unittest.TestCase):
    def test_surface_qualified_concede_profile_beats_newer_pooled_fallback(self):
        prior = profile(
            "old-id", "Alex Player", serve_rate=0.09, concede_rate=0.15,
            concede_rate_source="surface-qualified",
            concede_matches=6, concede_service_points=600,
            serve_matches=5,
        )
        prior.update({
            "serve_rate_season": 2025,
            "serve_rate_source": "prior-season-qualified",
            "serve_rate_sample_matches": 5,
            "serve_rate_sample_points": 500,
            "concede_rate_season": 2025,
        })
        current = profile(
            "new-id", "Alex Player", serve_rate=0.11, concede_rate=0.07,
            concede_rate_source="pooled-fallback",
            serve_matches=9,
        )
        current.update({
            "serve_rate_season": 2026,
            "serve_rate_source": "current-season-qualified",
            "serve_rate_sample_matches": 9,
            "serve_rate_sample_points": 900,
            "concede_rate_season": 2026,
        })

        result = compute_speed.dedupe_live_profiles([prior, current])

        self.assertEqual(1, len(result))
        self.assertAlmostEqual(0.11, result[0]["serve_rate"])
        self.assertAlmostEqual(0.15, result[0]["concede_rate"])
        self.assertEqual("surface-qualified", result[0]["concede_rate_source"])
        self.assertEqual(2025, result[0]["concede_rate_season"])


class InputValidationTests(unittest.TestCase):
    def test_rejects_non_finite_negative_or_impossible_ace_counts(self):
        base = {
            "tourney_level": "250", "winner_id": "p1", "loser_id": "p2",
            "w_svpt": "100", "l_svpt": "100", "w_ace": "8", "l_ace": "7",
            "surface": "Hard",
        }
        invalid = [
            dict(base, w_svpt="nan"),
            dict(base, w_ace="inf"),
            dict(base, w_ace="-1"),
            dict(base, w_ace="101"),
            dict(base, winner_id="p1", loser_id="p1"),
        ]
        self.assertEqual([], compute_speed.valid_rows(invalid))
        self.assertEqual(1, len(compute_speed.valid_rows([base])))


class DavisCupSourceWindowTests(unittest.TestCase):
    def test_historical_editions_and_validated_tml_2026_source_gate(self):
        for year in (2016, 2017, 2020, 2024):
            with self.subTest(year=year):
                self.assertTrue(is_supported_davis_cup_calculation_year("daviscup", year))

        for year in (1991, 2015, 2025, 2026, 2030):
            with self.subTest(year=year):
                self.assertFalse(is_supported_davis_cup_calculation_year("daviscup", year))

        self.assertTrue(is_supported_davis_cup_calculation_year(
            "daviscup", 2026, source=compute_speed.TML_DAVIS_CUP_SOURCE
        ))
        self.assertFalse(is_supported_davis_cup_calculation_year(
            "daviscup", 2026, source="TennisMyLife ATP Match Database"
        ))
        self.assertFalse(is_supported_davis_cup_calculation_year(
            "daviscup", 2026, source="Jeff Sackmann ATP archive (current-year fallback)"
        ))

        # The Davis Cup source window must not constrain ordinary ATP event history.
        self.assertTrue(is_supported_davis_cup_calculation_year("paris", 1991))
        self.assertTrue(is_supported_davis_cup_calculation_year("paris", 2026))

    def test_davis_cup_target_population_excludes_doubles(self):
        singles = {
            "tourney_name": "Davis Cup Finals QF: CZE vs CAN",
            "tourney_level": "D",
            "winner_id": "P1", "loser_id": "P2",
            "winner_name": "Tomas Machac", "loser_name": "Liam Draxl",
            "w_svpt": "70", "l_svpt": "90", "w_ace": "9", "l_ace": "6",
        }
        doubles = {
            **singles,
            "winner_id": "P3", "loser_id": "P4",
            "winner_name": "Adam Pavlasek / Patrik Rikl",
            "loser_name": "Felix Auger-Aliassime / Duncan Chan",
        }
        rows = compute_speed.valid_rows([singles, doubles])
        self.assertEqual(1, len(rows))
        self.assertEqual("Tomas Machac", rows[0]["winner_name"])

    def test_tml_ongoing_rows_merge_with_annual_rows_without_duplicates(self):
        annual = [{
            "tourney_id": "2026-M-DC-X", "tourney_date": "20261124", "match_num": "1",
            "winner_id": "P1", "loser_id": "P2", "score": "6-3 6-4",
            "w_ace": "4", "w_svpt": "70", "l_ace": "3", "l_svpt": "65",
        }]
        # Same rubber identity and score, but the ongoing snapshot contains corrected stats.
        ongoing = [
            {
                **annual[0],
                "w_ace": "8", "w_svpt": "72", "l_ace": "5", "l_svpt": "68",
            },
            # Same event date and match number, but another tie's player pair.
            {
                **annual[0],
                "winner_id": "P5", "loser_id": "P6",
                "winner_name": "Different Tie Winner", "loser_name": "Different Tie Opponent",
            },
            {
                "tourney_id": "2026-M-DC-X", "tourney_date": "20261125", "match_num": "2",
                "winner_id": "P3", "loser_id": "P4", "score": "6-4 6-4",
            },
        ]
        merged, added = compute_speed.merge_davis_cup_rows(annual, ongoing)
        self.assertEqual(2, added)
        self.assertEqual(3, len(merged))
        self.assertEqual("P4", merged[-1]["loser_id"])
        self.assertEqual("P5", merged[1]["winner_id"])
        self.assertEqual("8", merged[0]["w_ace"])
        self.assertEqual("72", merged[0]["w_svpt"])


class DavisCupSourceCoverageAttachmentTests(unittest.TestCase):
    def test_validated_phase_coverage_is_attached_to_matching_calc_targets(self):
        ratings = {
            "daviscup": {"calculationDiagnostics": {}},
            "daviscupfinal8": {"calculationDiagnostics": {}},
            "paris": {"calculationDiagnostics": {}},
        }
        audit = {
            "validatedSource": True,
            "phases": {
                "restOfDavisCup": {
                    "identifiedSingles": 183,
                    "completedPlayedSingles": 183,
                    "completedWithValidServeStats": 148,
                    "completedMissingServeStats": 35,
                    "completedMalformedStats": 0,
                },
                "final8": {
                    "identifiedSingles": 8,
                    "completedPlayedSingles": 8,
                    "completedWithValidServeStats": 8,
                    "completedMissingServeStats": 0,
                    "completedMalformedStats": 0,
                },
            },
        }

        result = compute_speed.attach_davis_cup_source_coverage(ratings, audit)

        self.assertIs(result, ratings)
        self.assertEqual({
            "sourceIdentifiedSingles": 183,
            "sourceCompletedSingles": 183,
            "sourceMatchesWithValidServeStats": 148,
            "sourceMatchesMissingServeStats": 35,
            "sourceMatchesMalformedServeStats": 0,
        }, ratings["daviscup"]["calculationDiagnostics"])
        self.assertEqual({
            "sourceIdentifiedSingles": 8,
            "sourceCompletedSingles": 8,
            "sourceMatchesWithValidServeStats": 8,
            "sourceMatchesMissingServeStats": 0,
            "sourceMatchesMalformedServeStats": 0,
        }, ratings["daviscupfinal8"]["calculationDiagnostics"])
        self.assertEqual({}, ratings["paris"]["calculationDiagnostics"])

    def test_unvalidated_source_coverage_is_never_published(self):
        ratings = {"daviscup": {"calculationDiagnostics": {}}}
        result = compute_speed.attach_davis_cup_source_coverage(
            ratings,
            {"validatedSource": False, "phases": {"restOfDavisCup": {
                "completedPlayedSingles": 183,
                "completedWithValidServeStats": 148,
                "completedMissingServeStats": 35,
            }}},
        )
        self.assertIs(result, ratings)
        self.assertEqual({}, ratings["daviscup"]["calculationDiagnostics"])


class DavisCupCoverageAuditTests(unittest.TestCase):
    def test_audit_disjointly_classifies_played_missing_invalid_unplayed_and_walkover(self):
        base = {
            "tourney_id": "2026-M-DC-X",
            "tourney_name": "Davis Cup Finals: ITA vs KOR",
            "tourney_level": "D",
            "tourney_date": "20261124",
            "winner_id": "P1", "winner_name": "Player One",
            "loser_id": "P2", "loser_name": "Player Two",
        }
        rows = [
            {
                **base, "match_num": "1", "score": "6-4 6-4",
                "w_ace": "5", "w_svpt": "60", "l_ace": "3", "l_svpt": "55",
            },
            {
                **base, "match_num": "2", "winner_id": "P3", "loser_id": "P4",
                "score": "6-4 6-4", "w_ace": "", "w_svpt": "", "l_ace": "", "l_svpt": "",
            },
            {
                **base, "match_num": "3", "winner_id": "P5", "loser_id": "P6",
                "score": "6-4 6-4", "w_ace": "-1", "w_svpt": "60", "l_ace": "3", "l_svpt": "55",
            },
            {
                **base, "match_num": "4", "winner_id": "P7", "loser_id": "P8",
                "score": "", "w_ace": "", "w_svpt": "", "l_ace": "", "l_svpt": "",
            },
            {
                **base, "match_num": "5", "winner_id": "P9", "loser_id": "P10",
                "score": "W/O", "w_ace": "", "w_svpt": "", "l_ace": "", "l_svpt": "",
            },
            {
                **base, "tourney_id": "2026-M-DC-2026-FLS-M-ITA-KOR-01",
                "match_num": "7", "winner_id": "P13", "loser_id": "P14",
                "winner_name": "Final 8 Winner", "loser_name": "Final 8 Opponent",
                "score": "6-4 6-4", "w_ace": "7", "w_svpt": "65", "l_ace": "4", "l_svpt": "61",
            },
            {
                **base, "match_num": "6", "winner_id": "P11", "loser_id": "P12",
                "winner_name": "Doubles A / Doubles B",
                "score": "6-4 6-4", "w_ace": "5", "w_svpt": "60", "l_ace": "3", "l_svpt": "55",
            },
        ]
        audit = compute_speed.davis_cup_coverage_audit(rows, 2026)
        self.assertEqual(7, audit["sourceRowsAfterMerge"])
        self.assertEqual(
            audit["sourceRowsAfterMerge"],
            audit["excludedDoubles"] + audit["rowsWithoutPlayerIds"] + audit["identifiedSingles"],
        )
        self.assertEqual(1, audit["excludedDoubles"])
        self.assertEqual(6, audit["identifiedSingles"])
        self.assertEqual(2, audit["completedWithValidServeStats"])
        self.assertEqual(1, audit["completedMissingServeStats"])
        self.assertEqual(1, audit["completedMalformedStats"])
        self.assertEqual(1, audit["scorelessSingles"])
        self.assertEqual(1, audit["walkoverOrNoPlaySingles"])
        self.assertEqual(
            audit["identifiedSingles"],
            audit["completedPlayedSingles"] +
            audit["scorelessSingles"] +
            audit["walkoverOrNoPlaySingles"],
        )
        self.assertEqual(
            audit["completedPlayedSingles"],
            audit["completedWithValidServeStats"] +
            audit["completedMissingServeStats"] +
            audit["completedMalformedStats"],
        )
        phases = audit["phases"]
        rest = phases["restOfDavisCup"]
        final8 = phases["final8"]
        self.assertEqual(6, rest["sourceRowsAfterMerge"])
        self.assertEqual(5, rest["identifiedSingles"])
        self.assertEqual(1, rest["completedWithValidServeStats"])
        self.assertEqual(1, rest["completedMissingServeStats"])
        self.assertEqual(1, rest["completedMalformedStats"])
        self.assertEqual(0, final8["excludedDoubles"])
        self.assertEqual(1, final8["sourceRowsAfterMerge"])
        self.assertEqual(1, final8["identifiedSingles"])
        self.assertEqual(1, final8["completedWithValidServeStats"])
        self.assertEqual(0, final8["completedMissingServeStats"])
        self.assertEqual(0, final8["completedMalformedStats"])
        for key in (
            "sourceRowsAfterMerge", "excludedDoubles", "rowsWithoutPlayerIds",
            "identifiedSingles", "scorelessSingles", "walkoverOrNoPlaySingles",
            "completedPlayedSingles", "completedWithValidServeStats",
            "completedMissingServeStats", "completedMalformedStats",
        ):
            self.assertEqual(audit[key], rest[key] + final8[key], key)


class LeaveOneEventOutProductionTests(unittest.TestCase):
    def test_atp_finals_2026_is_a_supported_historical_calc_target(self):
        rows = []
        for event, level, event_date, aces in (
            ("Rome Masters", "M", "20261102", 8),
            ("ATP Finals", "F", "20261115", 10),
        ):
            for _ in range(10):
                rows.append({
                    "tourney_name": event, "tourney_level": level, "surface": "Hard",
                    "tourney_date": event_date, "winner_id": "p1", "loser_id": "p2",
                    "winner_name": "Player One", "loser_name": "Player Two",
                    "w_svpt": 100, "l_svpt": 100, "w_ace": aces, "l_ace": aces,
                })
        self.assertEqual("atpfinals", compute_speed.tournament_id("ATP Finals"))
        self.assertEqual("atpfinals", compute_speed.tournament_id("Nitto ATP Finals"))
        self.assertEqual("atpfinals", compute_speed.tournament_id("Tour Finals"))
        compute_speed._PROFILE_YEAR_CACHE.clear()
        prior_rows = [{
            "tourney_name": "Prior Year", "tourney_level": "M", "surface": "Hard",
            "winner_id": "p1", "loser_id": "p2", "w_svpt": 100, "l_svpt": 100,
            "w_ace": 8, "l_ace": 8,
        }]
        coverage = {
            "tour_prior_sides": 0,
            "career_history_server_sides": 0,
            "career_history_returner_sides": 0,
            "tour_prior_server_profiles": 0,
            "tour_prior_returner_profiles": 0,
        }
        with patch.object(compute_speed, "_prior_year_rows", return_value=prior_rows), patch.object(compute_speed, "build_live_profiles", return_value={}), patch.object(compute_speed, "player_rates", return_value={}), patch.object(compute_speed, "ensure_event_profiles", return_value=coverage), patch.object(compute_speed, "event_match_ratio_clusters", side_effect=lambda event_rows, profiles, rate: [[1.0, 1.0] for _ in event_rows]):
            ratings = compute_speed.season_ratings(2026, rows)
        self.assertIn("atpfinals", ratings)
        self.assertEqual(10, ratings["atpfinals"]["matches"])
        self.assertEqual("2026-11-15", ratings["atpfinals"]["calculationDiagnostics"]["chronologicalCutoff"])
        self.assertEqual("2026-11-15", ratings["atpfinals"]["calculationDiagnostics"]["eventStartDate"])
        self.assertEqual(0, ratings["atpfinals"]["calculationDiagnostics"]["quarantineDays"])
        self.assertEqual(
            "legacy_max_event_window_by_source_level",
            ratings["atpfinals"]["calculationDiagnostics"]["chronologyRule"],
        )
        compute_speed._PROFILE_YEAR_CACHE.clear()

    def test_later_tournament_rows_do_not_change_earlier_event_rating(self):
        early_rows = []
        for event, event_date, aces in (
            ("Rome Masters", "20261014", 7),
            ("Paris Masters", "20261102", 8),
        ):
            for _ in range(12):
                early_rows.append({
                    "tourney_name": event, "tourney_level": "M", "surface": "Hard",
                    "tourney_date": event_date, "winner_id": "p1", "loser_id": "p2",
                    "w_svpt": 100, "l_svpt": 100, "w_ace": aces, "l_ace": aces,
                })
        future_rows = [{
            "tourney_name": "Tour Finals", "tourney_level": "F", "surface": "Hard",
            "tourney_date": "20261120", "winner_id": "p1", "loser_id": "p2",
            "w_svpt": 100, "l_svpt": 100, "w_ace": 35, "l_ace": 35,
        } for _ in range(12)]

        with patch.object(compute_speed, "build_live_profiles", return_value={}), \
             patch.object(compute_speed, "player_rates", return_value={}), \
             patch.object(compute_speed, "_prior_year_rows", return_value=[{
                 "tourney_name": "Prior Year", "tourney_level": "M", "surface": "Hard",
                 "winner_id": "p1", "loser_id": "p2", "w_svpt": 100, "l_svpt": 100,
                 "w_ace": 8, "l_ace": 8,
             }]), \
             patch.object(compute_speed, "ensure_event_profiles", return_value={
                 "tour_prior_sides": 0,
                 "career_history_server_sides": 0,
                 "career_history_returner_sides": 0,
                 "tour_prior_server_profiles": 0,
                 "tour_prior_returner_profiles": 0,
             }), \
             patch.object(compute_speed, "event_match_ratio_clusters",
                          side_effect=lambda rows, profiles, rate: [[1.0, 1.0] for _ in rows]):
            first = compute_speed.season_ratings(2026, early_rows)
            second = compute_speed.season_ratings(2026, early_rows + future_rows)
        self.assertEqual(first["paris"]["speed"], second["paris"]["speed"])
        self.assertEqual(first["rome"]["speed"], second["rome"]["speed"])

    def test_2026_davis_cup_is_target_only_and_requires_validated_tml_source(self):
        rows = []
        for event, level, aces in (
            ("Paris Masters", "M", 8),
            ("Rome Masters", "M", 9),
            ("Davis Cup Finals QF: CZE vs CAN", "D", 11),
        ):
            for match_num in range(10):
                rows.append({
                    "tourney_name": event, "tourney_level": level, "surface": "Hard",
                    "tourney_date": {"Paris Masters": "20261102", "Rome Masters": "20261014", "Davis Cup Finals QF: CZE vs CAN": "20261124"}[event],
                    "winner_id": "p1", "loser_id": "p2",
                    "winner_name": "Player One", "loser_name": "Player Two",
                    "w_svpt": 100, "l_svpt": 100, "w_ace": aces, "l_ace": 7,
                    "match_num": str(match_num + 1),
                })

        compute_speed._PROFILE_YEAR_CACHE.clear()
        with patch.object(compute_speed, "_profile_year_rates", return_value={}):
            without_source = compute_speed.season_ratings(2026, rows)
        self.assertNotIn("daviscup", without_source)

        real_player_rates = compute_speed.player_rates
        compute_speed._PROFILE_YEAR_CACHE.clear()
        with patch.object(compute_speed, "_profile_year_rates", return_value={}), \
             patch.object(compute_speed, "player_rates", wraps=real_player_rates) as profiles:
            with_source = compute_speed.season_ratings(
                2026, rows, source=compute_speed.TML_DAVIS_CUP_SOURCE,
            )

        self.assertIn("daviscup", with_source)
        self.assertEqual({"paris", "rome", "daviscup"}, set(with_source))
        # Every training invocation contains only the two standard ATP targets. The Davis Cup
        # target's 10 matches are observed for its own rating but never enter profile fitting.
        for call in profiles.call_args_list:
            self.assertTrue(all(row["tourney_level"] != "D" for row in call.args[0]))
        self.assertEqual(
            without_source["paris"]["speed"], with_source["paris"]["speed"],
        )
        self.assertEqual(
            without_source["rome"]["speed"], with_source["rome"]["speed"],
        )
        compute_speed._PROFILE_YEAR_CACHE.clear()

    def test_event_profiles_exclude_own_later_and_overlapping_tournaments(self):
        rows = []
        for event, event_date in (
            ("Rome Masters", "20260501"),
            ("Madrid Masters", "20260925"),  # Starts six days before Paris; it overlaps.
            ("Paris Masters", "20261001"),
        ):
            for _ in range(10):
                aces = 35 if event == "Madrid Masters" else 8
                rows.append({
                    "tourney_name": event, "tourney_level": "M", "surface": "Hard",
                    "tourney_date": event_date,
                    "winner_id": "p1", "loser_id": "p2",
                    "w_svpt": 100, "l_svpt": 100, "w_ace": aces, "l_ace": aces,
                })

        real_player_rates = compute_speed.player_rates
        compute_speed._PROFILE_YEAR_CACHE.clear()
        with (
            patch.object(compute_speed, "_profile_year_rates", return_value={}),
            patch.object(compute_speed, "player_rates", wraps=real_player_rates) as profiles,
        ):
            ratings = compute_speed.season_ratings(2026, rows)

        self.assertEqual({"paris", "rome", "madrid"}, set(ratings))
        # Paris can use Rome (months earlier), but not Madrid, which began only six
        # days before Paris and may contain later rounds played after Paris began.
        rome_only_training = [
            call.args[0] for call in profiles.call_args_list
            if call.args[0] and {row["tourney_name"] for row in call.args[0]} == {"Rome Masters"}
        ]
        self.assertEqual(2, len(rome_only_training))
        self.assertTrue(all(len(training_rows) == 10 for training_rows in rome_only_training))
        self.assertTrue(all(
            not any(
                row["tourney_name"] == "Madrid Masters" and row["tourney_date"] == "20260925"
                for row in call.args[0]
            )
            for call in profiles.call_args_list if call.args[0]
        ))
        self.assertEqual(3, profiles.call_count)
        for call in profiles.call_args_list:
            self.assertEqual(150.0, call.kwargs["prior_points"])

    def test_tml_match_days_use_pre_target_matches_from_overlapping_events(self):
        def match(event, match_date, *, aces=8, timestamp=None):
            row = {
                "tourney_name": event,
                "tourney_level": "M",
                "surface": "Hard",
                "tourney_date": match_date,
                "winner_id": "p1",
                "loser_id": "p2",
                "winner_name": "Player One",
                "loser_name": "Player Two",
                "score": "6-3 6-4",
                "w_svpt": 100,
                "l_svpt": 100,
                "w_ace": aces,
                "l_ace": aces,
            }
            if timestamp:
                row["actual_start_at_utc"] = timestamp
                row["start_time_kind"] = "actual"
            return row

        earlier = [
            match("Madrid Masters", "20260925"),
            match("Madrid Masters", "20260928"),
            match("Madrid Masters", "20260930"),
        ]
        same_day = match("Madrid Masters", "20261001", aces=35)
        later = match("Madrid Masters", "20261002", aces=35)
        one_date_edition = match("Dallas Open", "20260920", aces=35)
        one_date_edition["tourney_level"] = "250"
        one_date_same_day = match("Lyon Open", "20261001", aces=35)
        one_date_same_day["tourney_level"] = "250"
        target = [
            match("Paris Masters", "20261001") for _ in range(5)
        ] + [
            match("Paris Masters", "20261002") for _ in range(5)
        ]

        source = "TennisMyLife ATP Match Database"
        precision_by_event = compute_speed._source_event_date_granularity(
            earlier + [same_day, later, one_date_edition, one_date_same_day] + target, source,
        )
        self.assertEqual("match_day", precision_by_event[compute_speed._source_event_key(earlier[0])])
        self.assertEqual("match_day", precision_by_event[compute_speed._source_event_key(target[0])])
        one_date_key = compute_speed._source_event_key(one_date_edition)
        self.assertEqual("tournament_start", precision_by_event[one_date_key])
        self.assertEqual(
            "mixed",
            compute_speed._source_match_date_granularity(
                earlier + [same_day, later, one_date_edition, one_date_same_day] + target, source,
            ),
        )
        # The one-date Dallas edition cannot claim 20 September is an exact match day,
        # but its maximum 8-day ATP 250 window ends 27 September and is safely before Paris.
        self.assertEqual(date(2026, 9, 27), compute_speed._legacy_event_window_end_date(one_date_edition))
        self.assertTrue(compute_speed._row_precedes_target(
            one_date_edition, date(2026, 10, 1), precision_by_event[one_date_key],
        ))
        long_slam = {
            **one_date_edition,
            "tourney_name": "Roland Garros",
            "tourney_level": "G",
            "tourney_date": "20260917",
        }
        # A fixed 14-day cutoff would have admitted this 17 September row at a 1 October
        # target, even though a 15-day Slam could still be finishing on/after 1 October.
        self.assertEqual(date(2026, 10, 1), compute_speed._legacy_event_window_end_date(long_slam))
        self.assertFalse(compute_speed._row_precedes_target(
            long_slam, date(2026, 10, 1), "tournament_start",
        ))

        compute_speed._PROFILE_YEAR_CACHE.clear()
        with (
            patch.object(compute_speed, "_prior_year_rows", return_value=[]),
            patch.object(compute_speed, "_profile_year_rates", return_value={}),
            patch.object(compute_speed, "player_rates", wraps=compute_speed.player_rates) as profiles,
        ):
            baseline = compute_speed.season_ratings(2026, earlier + target, source=source)
            with_future = compute_speed.season_ratings(
                2026, earlier + [same_day, later, one_date_edition, one_date_same_day] + target, source=source,
            )

        self.assertIn("paris", baseline)
        self.assertIn("paris", with_future)
        self.assertEqual(baseline["paris"]["speed"], with_future["paris"]["speed"])
        diagnostics = with_future["paris"]["calculationDiagnostics"]
        self.assertEqual("match_day", diagnostics["chronologyPrecision"])
        self.assertEqual("match_day", diagnostics["targetDateGranularity"])
        self.assertEqual("mixed", diagnostics["sourceDateGranularity"])
        self.assertEqual("strictly_before_target_local_match_day", diagnostics["chronologyRule"])
        self.assertEqual(0, diagnostics["quarantineDays"])
        self.assertEqual("2026-09-28", diagnostics["trainingMatchDateMax"])
        self.assertEqual(1, diagnostics["sameDayExcludedMatches"])
        self.assertEqual(1, diagnostics["dateIntervalExcludedMatches"])
        self.assertEqual(1, diagnostics["legacyFallbackEventWindowExcludedMatches"])
        self.assertEqual(1, diagnostics["legacyFallbackTrainingMatches"])

        # The Paris profile fit can use Madrid's 25/28 September matches, even though
        # Madrid overlaps Paris, but never the 1/2 October matches played on/after Paris began.
        paris_training = [
            call.args[0] for call in profiles.call_args_list
            if call.args[0]
            and {row["tourney_name"] for row in call.args[0]} == {"Madrid Masters"}
            and any(row["tourney_date"] == "20260928" for row in call.args[0])
        ]
        observed_profile_inputs = [
            [(row.get("tourney_name"), row.get("tourney_date")) for row in call.args[0]]
            for call in profiles.call_args_list if call.args
        ]
        self.assertTrue(paris_training, repr(observed_profile_inputs))
        self.assertTrue(all(
            {row["tourney_date"] for row in rows} == {"20260925", "20260928"}
            for rows in paris_training
        ))
        compute_speed._PROFILE_YEAR_CACHE.clear()

    def test_missing_stat_target_first_match_still_sets_chronology_start(self):
        def match(event, match_date, *, valid=True, aces=8):
            row = {
                "tourney_name": event,
                "tourney_level": "M",
                "surface": "Hard",
                "tourney_date": match_date,
                "winner_id": "p1",
                "loser_id": "p2",
                "winner_name": "Player One",
                "loser_name": "Player Two",
                "score": "6-3 6-4",
                "w_svpt": 100 if valid else "",
                "l_svpt": 100 if valid else "",
                "w_ace": aces if valid else "",
                "l_ace": aces if valid else "",
            }
            return row

        rows = [
            match("Madrid Masters", "20260925"),
            match("Madrid Masters", "20260928"),
            match("Madrid Masters", "20260930"),
            # This first Paris match has a score/date but lacks serve statistics,
            # so it is not rateable, but it must still establish the target start.
            match("Paris Masters", "20261001", valid=False),
        ]
        rows += [match("Paris Masters", "20261003") for _ in range(5)]
        rows += [match("Paris Masters", "20261004") for _ in range(5)]

        compute_speed._PROFILE_YEAR_CACHE.clear()
        with (
            patch.object(compute_speed, "_prior_year_rows", return_value=[]),
            patch.object(compute_speed, "_profile_year_rates", return_value={}),
            patch.object(compute_speed, "player_rates", wraps=compute_speed.player_rates) as profiles,
        ):
            ratings = compute_speed.season_ratings(
                2026, rows, source="TennisMyLife ATP Match Database",
            )

        self.assertIn("paris", ratings)
        diagnostics = ratings["paris"]["calculationDiagnostics"]
        self.assertEqual("2026-10-01", diagnostics["eventStartDate"])
        self.assertEqual("2026-10-04", diagnostics["eventLastObservedMatchDate"])
        self.assertEqual("match_day", diagnostics["targetDateGranularity"])
        self.assertEqual("2026-09-28", diagnostics["trainingMatchDateMax"])
        profile_inputs = [
            call.args[0] for call in profiles.call_args_list
            if call.args and call.args[0]
            and {row["tourney_name"] for row in call.args[0]} == {"Madrid Masters"}
        ]
        self.assertTrue(profile_inputs)
        self.assertTrue(all(
            {row["tourney_date"] for row in training} == {"20260925", "20260928"}
            for training in profile_inputs
        ))
        compute_speed._PROFILE_YEAR_CACHE.clear()

    def test_date_only_precedence_is_timezone_safe_at_adjacent_day_boundaries(self):
        target = date(2026, 10, 1)
        # A day only two calendar days earlier can still overlap in UTC when the
        # source venue is UTC-12 and target venue is UTC+14.
        self.assertFalse(compute_speed._match_day_definitely_precedes_target(date(2026, 9, 29), target))
        # Three days earlier is safely before the target under the full civil-time range.
        self.assertTrue(compute_speed._match_day_definitely_precedes_target(date(2026, 9, 28), target))
        self.assertFalse(compute_speed._match_day_definitely_precedes_target(target, target))

    def test_doubles_dates_do_not_upgrade_singles_source_precision(self):
        singles = {
            "tourney_name": "Dallas Open",
            "tourney_level": "250",
            "tourney_date": "20260920",
            "winner_id": "p1",
            "loser_id": "p2",
            "winner_name": "Player One",
            "loser_name": "Player Two",
        }
        doubles = {
            **singles,
            "tourney_date": "20260922",
            "winner_id": "d1",
            "loser_id": "d2",
            "winner_name": "Player A / Player B",
            "loser_name": "Player C / Player D",
        }
        self.assertEqual(
            "tournament_start",
            compute_speed._source_event_date_granularity(
                [singles, doubles], "TennisMyLife ATP Match Database",
            )[compute_speed._source_event_key(singles)],
        )

    def test_scheduled_order_of_play_times_are_not_actual_match_timestamps(self):
        scheduled_only = {
            "scheduled_at": "2026-10-01T13:00:00Z",
            "not_before_utc": "2026-10-01T13:00:00Z",
            "match_start_utc": "2026-10-01T13:00:00Z",
            "match_start_at": "2026-10-01T13:00:00Z",
            "match_datetime_utc": "2026-10-01T13:00:00Z",
        }
        self.assertIsNone(compute_speed._match_start_timestamp(scheduled_only))
        self.assertIsNone(compute_speed._match_start_timestamp({
            "start_time_kind": "scheduled",
            "started_at": "2026-10-01T13:00:00Z",
        }))

        # Generic adapter fields become usable only when the source explicitly labels
        # them as an actual observed start, with an offset-aware timestamp.
        explicitly_actual = {
            **scheduled_only,
            "start_time_kind": "actual",
        }
        self.assertEqual(
            datetime(2026, 10, 1, 13, 0, tzinfo=timezone.utc),
            compute_speed._match_start_timestamp(explicitly_actual),
        )
        self.assertIsNone(compute_speed._match_start_timestamp({
            "actual_start_at_utc": "2026-10-01T13:00:00",
        }))

    def test_match_timestamps_can_order_same_day_matches_when_offsets_are_present(self):
        def match(event, match_date, timestamp=None, aces=8, finish_timestamp=None):
            row = {
                "tourney_name": event,
                "tourney_level": "M",
                "surface": "Hard",
                "tourney_date": match_date,
                "winner_id": "p1",
                "loser_id": "p2",
                "winner_name": "Player One",
                "loser_name": "Player Two",
                "score": "6-3 6-4",
                "w_svpt": 100,
                "l_svpt": 100,
                "w_ace": aces,
                "l_ace": aces,
            }
            if timestamp:
                row["actual_start_at_utc"] = timestamp
            if finish_timestamp:
                row["match_finished_at_utc"] = finish_timestamp
            return row

        rows = [
            match("Madrid Masters", "20260930"),
            # A confirmed finish before the target's first match is eligible.
            match("Madrid Masters", "20261001", "2026-10-01T13:00:00Z",
                  finish_timestamp="2026-10-01T13:45:00Z"),
            # A later start is excluded even without a recorded finish.
            match("Madrid Masters", "20261001", "2026-10-01T15:00:00Z", aces=35),
        ]
        target = [
            match("Paris Masters", "20261001", "2026-10-01T14:00:00Z")
            for _ in range(10)
        ]

        compute_speed._PROFILE_YEAR_CACHE.clear()
        with (
            patch.object(compute_speed, "_prior_year_rows", return_value=[]),
            patch.object(compute_speed, "_profile_year_rates", return_value={}),
            patch.object(compute_speed, "player_rates", wraps=compute_speed.player_rates) as profiles,
        ):
            ratings = compute_speed.season_ratings(
                2026, rows + target, source="TennisMyLife ATP Match Database",
            )

        self.assertIn("paris", ratings)
        diagnostics = ratings["paris"]["calculationDiagnostics"]
        self.assertEqual("match_timestamp", diagnostics["chronologyPrecision"])
        self.assertEqual("strictly_before_target_match_timestamp_utc", diagnostics["chronologyRule"])
        self.assertEqual(0, diagnostics["quarantineDays"])
        same_day_training = [
            row for call in profiles.call_args_list for row in call.args[0]
            if row.get("tourney_name") == "Madrid Masters"
            and row.get("tourney_date") == "20261001"
        ]
        self.assertEqual(1, len(same_day_training))
        self.assertEqual("2026-10-01T13:00:00Z", same_day_training[0]["actual_start_at_utc"])
        compute_speed._PROFILE_YEAR_CACHE.clear()

    def test_next_gen_is_rated_as_a_target_but_never_trains_or_normalises_standard_atp(self):
        standard_rows = []
        all_rows = []
        for event, level, aces in (
            ("Paris Masters", "M", 8),
            ("Rome Masters", "M", 8),
            # Short-set/no-ad format can produce a much higher per-service-point ace rate.
            ("Next Gen Finals", "F", 20),
        ):
            event_rows = [{
                "tourney_name": event, "tourney_level": level, "surface": "Hard",
                "tourney_date": {"Paris Masters": "20241104", "Rome Masters": "20241007", "Next Gen Finals": "20241218"}[event],
                "winner_id": "p1", "loser_id": "p2",
                "w_svpt": 100, "l_svpt": 100, "w_ace": aces, "l_ace": aces,
            } for _ in range(10)]
            all_rows.extend(event_rows)
            if event != "Next Gen Finals":
                standard_rows.extend(event_rows)

        real_player_rates = compute_speed.player_rates
        compute_speed._PROFILE_YEAR_CACHE.clear()
        with patch.object(compute_speed, "_profile_year_rates", return_value={}):
            standard_ratings = compute_speed.season_ratings(2024, standard_rows)

        compute_speed._PROFILE_YEAR_CACHE.clear()
        with patch.object(compute_speed, "_profile_year_rates", return_value={}), \
             patch.object(compute_speed, "player_rates", wraps=real_player_rates) as profiles:
            ratings = compute_speed.season_ratings(2024, all_rows)

        self.assertEqual({"paris", "rome", "nextgen"}, set(ratings))
        self.assertEqual(3, profiles.call_count)
        for call in profiles.call_args_list:
            training_rows = call.args[0]
            event_names = {row["tourney_name"] for row in training_rows}
            self.assertNotIn("Next Gen Finals", event_names)
        # A non-standard target can exceed 2.0, but must not pull standard events'
        # normaliser upwards. The full point estimate remains available rather than clipped.
        self.assertGreater(ratings["nextgen"]["speed"], 2.0)
        self.assertAlmostEqual(standard_ratings["paris"]["speed"], ratings["paris"]["speed"], places=12)
        self.assertAlmostEqual(standard_ratings["rome"]["speed"], ratings["rome"]["speed"], places=12)
        compute_speed._PROFILE_YEAR_CACHE.clear()


    def test_next_gen_is_excluded_from_historical_player_profile_training(self):
        rows = [
            {
                "tourney_name": event,
                "tourney_level": level,
                "surface": "Hard",
                "winner_id": "p1",
                "loser_id": "p2",
                "w_svpt": 100,
                "l_svpt": 100,
                "w_ace": 8,
                "l_ace": 8,
            }
            for event, level in (("Next Gen Finals", "F"), ("Paris Masters", "M"))
        ]
        compute_speed._PROFILE_YEAR_CACHE.pop(2024, None)
        with patch.object(compute_speed, "load", return_value=rows), \
             patch.object(compute_speed, "player_rates", wraps=compute_speed.player_rates) as profiles:
            compute_speed._profile_year_rates(2024)
        self.assertEqual(1, profiles.call_count)
        trained_rows = profiles.call_args.args[0]
        self.assertEqual(["Paris Masters"], [row["tourney_name"] for row in trained_rows])
        compute_speed._PROFILE_YEAR_CACHE.pop(2024, None)


class SameSeasonIdentityCollisionTests(unittest.TestCase):
    def test_same_name_same_season_ids_are_excluded_even_when_rates_match(self):
        profiles = []
        for player_id in ("archive-id-one", "archive-id-two"):
            item = profile(
                player_id, "A Player", serve_rate=0.08, concede_rate=0.07,
                concede_rate_source="surface-qualified",
            )
            item.update({
                "serve_rate_season": 2026,
                "concede_rate_season": 2026,
                "serve_rate_source": "current-season-qualified",
                "serve_rate_sample_matches": 8,
                "serve_rate_sample_points": 500,
                "concede_service_points": 500,
            })
            profiles.append(item)

        deduped, diagnostics = compute_speed.dedupe_live_profiles_with_diagnostics(profiles)
        self.assertEqual([], deduped)
        self.assertEqual(1, diagnostics["ambiguousNameCollisionsExcluded"])


class LiveEventExclusionTests(unittest.TestCase):
    def test_fresh_manifest_excludes_active_current_season_events(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / "live.json"
            manifest.write_text(json.dumps({"generated": "2026-11-07T23:00:00Z", "events": [
                {"t": "paris", "s": 2026, "status": "in_progress", "start": "2026-11-02", "end": "2026-11-08"},
                {"t": "vienna", "s": 2026, "status": "in_progress", "start": "2026-10-26", "end": "2026-11-01"},
            ]}), encoding="utf-8")
            result = compute_speed.live_event_exclusion(live_path=manifest, today=date(2026, 11, 8),
                now=datetime(2026, 11, 8, 5, 30, tzinfo=timezone.utc))
            self.assertTrue(result["fresh"])
            self.assertEqual(["paris"], result["eventIds"])

    def test_stale_manifest_is_not_trusted(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / "live.json"
            manifest.write_text(json.dumps({"generated": "2026-10-20T00:00:00Z", "events": []}), encoding="utf-8")
            result = compute_speed.live_event_exclusion(live_path=manifest, today=date(2026, 11, 8),
                now=datetime(2026, 11, 8, 5, 30, tzinfo=timezone.utc))
            self.assertFalse(result["fresh"])

    def test_active_event_rows_are_removed_from_baseline_training(self):
        rows = [{"tourney_name": "Paris Masters"}, {"tourney_name": "Rome Masters"}]
        filtered = compute_speed.exclude_live_event_rows(rows, {"paris"})
        self.assertEqual(["Rome Masters"], [row["tourney_name"] for row in filtered])

    def test_scheduled_event_is_excluded_only_inside_its_live_date_window(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / "live.json"
            manifest.write_text(json.dumps({
                "generated": "2026-12-09T00:00:00Z",
                "events": [
                    {
                        "t": "nextgen", "s": 2026, "status": "scheduled",
                        "start": "2026-12-09", "end": "2026-12-13",
                    },
                    {
                        "t": "paris", "s": 2026, "status": "scheduled",
                        "start": "2026-12-10", "end": "2026-12-15",
                    },
                ],
            }), encoding="utf-8")
            active = compute_speed.live_event_exclusion(
                live_path=manifest,
                today=date(2026, 12, 9),
                now=datetime(2026, 12, 9, 1, 0, tzinfo=timezone.utc),
            )
            self.assertTrue(active["fresh"])
            self.assertEqual(["nextgen"], active["eventIds"])


class ProductionIntervalAndSmallSampleTests(unittest.TestCase):
    def test_match_cluster_interval_is_reproducible(self):
        clusters = [[0.3, 0.5], [1.5, 1.7], [0.6, 0.8], [1.2, 1.4]]
        first = compute_speed.bootstrap_event_interval(clusters, 1.0, iterations=200, seed=17)
        second = compute_speed.bootstrap_event_interval(clusters, 1.0, iterations=200, seed=17)
        self.assertEqual(first, second)
        self.assertLess(first["low"], 1.0)
        self.assertGreater(first["high"], 1.0)

    def test_ten_to_nineteen_server_sides_are_primary_calc_but_not_normaliser_events(self):
        rows = []
        for event, count in (("Paris Masters", 5), ("Rome Masters", 5), ("Madrid Masters", 10)):
            for _ in range(count):
                rows.append({
                    "tourney_name": event, "tourney_level": "M", "surface": "Hard",
                    "tourney_date": {"Paris Masters": "20261102", "Rome Masters": "20261014", "Madrid Masters": "20261018"}[event],
                    "winner_id": "p1", "loser_id": "p2",
                    "w_svpt": 100, "l_svpt": 100, "w_ace": 8, "l_ace": 8,
                })

        def fake_clusters(event_rows, profiles, tour_rate):
            event = event_rows[0]["tourney_name"]
            ratio = {"Paris Masters": 4.0, "Rome Masters": 2.0, "Madrid Masters": 1.0}.get(event, 1.0)
            return [[ratio, ratio] for _ in event_rows]

        coverage = {
            "tour_prior_sides": 0,
            "career_history_server_sides": 0,
            "career_history_returner_sides": 0,
            "tour_prior_server_profiles": 0,
            "tour_prior_returner_profiles": 0,
        }
        compute_speed._PROFILE_YEAR_CACHE.clear()
        with patch.object(compute_speed, "_profile_year_rates", return_value={}), \
             patch.object(compute_speed, "event_match_ratio_clusters", side_effect=fake_clusters), \
             patch.object(compute_speed, "ensure_event_profiles", return_value=coverage):
            ratings = compute_speed.season_ratings(2026, rows)

        self.assertEqual({"paris", "rome", "madrid"}, set(ratings))
        for event in ("paris", "rome"):
            self.assertIn("speed", ratings[event])
            self.assertNotIn("provisionalSpeed", ratings[event])
            self.assertEqual(10, ratings[event]["adjustedServerSides"])
            self.assertIsNotNone(ratings[event]["speedCiLow"])
            self.assertIsNotNone(ratings[event]["speedCiHigh"])
        self.assertEqual(4.0, ratings["paris"]["speed"])
        # The earlier Rome target has a prior-season-only anchor; Paris is later and
        # uses the completed Rome result as its pre-event anchor.
        self.assertGreater(ratings["rome"]["speed"], 0.0)
        # Madrid is the first chronological target here, so it uses the
        # completed prior-season fallback; its own 20 sides cannot normalise itself.
        self.assertGreater(ratings["madrid"]["speed"], 0.0)
        self.assertEqual(20, ratings["madrid"]["adjustedServerSides"])

    def test_one_adjusted_server_side_is_enough_for_a_completed_event_calc(self):
        rows = []
        for event in ("Paris Masters", "Rome Masters"):
            rows.append({
                "tourney_name": event, "tourney_level": "M", "surface": "Hard",
                "tourney_date": "20261102" if event == "Paris Masters" else "20261014",
                "winner_id": "p1", "loser_id": "p2",
                "w_svpt": 100, "l_svpt": 100, "w_ace": 8, "l_ace": 8,
            })

        def one_side(event_rows, profiles, tour_rate):
            return [[1.5 if event_rows[0]["tourney_name"] == "Paris Masters" else 0.5]]

        coverage = {
            "tour_prior_sides": 0,
            "career_history_server_sides": 0,
            "career_history_returner_sides": 0,
            "tour_prior_server_profiles": 0,
            "tour_prior_returner_profiles": 0,
        }
        compute_speed._PROFILE_YEAR_CACHE.clear()
        with patch.object(compute_speed, "_profile_year_rates", return_value={}), \
             patch.object(compute_speed, "event_match_ratio_clusters", side_effect=one_side), \
             patch.object(compute_speed, "ensure_event_profiles", return_value=coverage):
            ratings = compute_speed.season_ratings(2026, rows)

        self.assertEqual({"paris", "rome"}, set(ratings))
        self.assertEqual(1, ratings["paris"]["adjustedServerSides"])
        self.assertEqual(1, ratings["rome"]["adjustedServerSides"])
        # Paris uses Rome as its only pre-event standard ATP anchor (0.5).
        # Rome has no prior same-season event and uses the prior-season fallback.
        self.assertGreater(ratings["paris"]["speed"], 0.0)
        self.assertGreater(ratings["rome"]["speed"], 0.0)
        # Do not publish a degenerate confidence interval from a single match cluster.
        self.assertIsNone(ratings["paris"]["speedCiLow"])
        self.assertIsNone(ratings["paris"]["speedCiHigh"])





class HistoricalEventAliasRegressionTests(unittest.TestCase):
    def test_adelaide_archive_editions_map_to_one_annual_event(self):
        self.assertEqual("adelaide", compute_speed.tournament_id("Adelaide 1"))
        self.assertEqual("adelaide", compute_speed.tournament_id("Adelaide 2"))
        self.assertEqual("adelaide", compute_speed.tournament_id("Adelaide International 1"))
        self.assertEqual("adelaide", compute_speed.tournament_id("Adelaide International 2"))

    def test_rio_2020_archive_label_maps_to_existing_rio_event(self):
        self.assertEqual("rio", compute_speed.tournament_id("ATP Rio de Janeiro"))
        self.assertEqual("rio", compute_speed.tournament_id("Rio De Janeiro"))


    def test_actual_match_finish_not_start_controls_same_day_profile_training(self):
        row = {
            "tourney_name": "Rome Masters",
            "tourney_level": "M",
            "surface": "Hard",
            "tourney_date": "20261010",
            "winner_id": "p1",
            "loser_id": "p2",
            "winner_name": "Player One",
            "loser_name": "Player Two",
            "w_svpt": 100,
            "l_svpt": 100,
            "w_ace": 8,
            "l_ace": 8,
            "start_time_kind": "actual",
            "started_at": "2026-10-10T08:00:00Z",
            "minutes": 240,
        }
        target_start = datetime.fromisoformat("2026-10-10T10:00:00+00:00")
        self.assertEqual(
            datetime.fromisoformat("2026-10-10T12:01:00+00:00"),
            compute_speed._match_end_timestamp(row),
        )
        self.assertFalse(
            compute_speed._row_precedes_target(row, date(2026, 10, 10), "match_day", target_start)
        )
        row["match_finished_at_utc"] = "2026-10-10T09:40:00Z"
        self.assertTrue(
            compute_speed._row_precedes_target(row, date(2026, 10, 10), "match_day", target_start)
        )

    def test_scheduled_start_and_not_before_times_are_never_actual_match_times(self):
        row = {
            "scheduled_at": "2026-10-10T08:00:00Z",
            "start_time_utc": "2026-10-10T08:00:00Z",
            "minutes": 120,
        }
        self.assertIsNone(compute_speed._match_start_timestamp(row))
        self.assertIsNone(compute_speed._match_end_timestamp(row))
        row["start_time_kind"] = "scheduled"
        self.assertIsNone(compute_speed._match_start_timestamp(row))
        row["start_time_kind"] = "actual"
        self.assertEqual(
            datetime.fromisoformat("2026-10-10T08:00:00+00:00"),
            compute_speed._match_start_timestamp(row),
        )

    def test_partial_concurrent_event_can_train_profiles_but_not_normalisation_anchor(self):
        def row(event, match_day, event_id):
            return {
                "tourney_id": event_id,
                "tourney_name": event,
                "tourney_level": "M",
                "surface": "Hard",
                "tourney_date": match_day,
                "winner_id": "p1",
                "loser_id": "p2",
                "winner_name": "Player One",
                "loser_name": "Player Two",
                "w_svpt": 100,
                "l_svpt": 100,
                "w_ace": 8,
                "l_ace": 8,
            }

        rows = [
            row("Madrid Masters", "20260925", "2026-1536"),
            row("Madrid Masters", "20260928", "2026-1536"),
            row("Madrid Masters", "20260930", "2026-1536"),
            row("Paris Masters", "20261001", "2026-414"),
            row("Paris Masters", "20261002", "2026-414"),
        ]
        source = "TennisMyLife ATP Match Database"
        precisions = compute_speed._source_event_date_granularity(rows, source)
        target_start = date(2026, 10, 1)
        profile_rows = [
            r for r in compute_speed.calculation_eligible_rows(compute_speed.valid_rows(rows))
            if compute_speed.tournament_id(r["tourney_name"]) != "paris"
            and compute_speed._row_precedes_target(
                r, target_start,
                precisions.get(compute_speed._source_event_key(r), "tournament_start"),
                None,
            )
        ]
        self.assertEqual(["20260925", "20260928"], sorted(r["tourney_date"] for r in profile_rows))
        with patch.object(compute_speed, "_prior_year_rows", return_value=[]):
            anchor_rows, anchor_mode, anchor_scores = compute_speed._chronological_normalisation_anchor_rows(
                2026, rows, "paris", target_start, profiles={}, tour_rate=0.08,
            )
        self.assertEqual([], anchor_rows)
        self.assertEqual("no_completed_event_anchor", anchor_mode)

    def test_partial_concurrent_event_can_train_profiles_but_not_normalisation_anchor(self):
        def row(event, match_day, event_id):
            return {
                "tourney_id": event_id,
                "tourney_name": event,
                "tourney_level": "M",
                "surface": "Hard",
                "tourney_date": match_day,
                "winner_id": "p1",
                "loser_id": "p2",
                "winner_name": "Player One",
                "loser_name": "Player Two",
                "w_svpt": 100,
                "l_svpt": 100,
                "w_ace": 8,
                "l_ace": 8,
            }

        rows = [
            row("Madrid Masters", "20260925", "2026-1536"),
            row("Madrid Masters", "20260928", "2026-1536"),
            row("Madrid Masters", "20260930", "2026-1536"),
            row("Paris Masters", "20261001", "2026-414"),
            row("Paris Masters", "20261002", "2026-414"),
        ]
        source = "TennisMyLife ATP Match Database"
        precisions = compute_speed._source_event_date_granularity(rows, source)
        target_start = date(2026, 10, 1)
        profile_rows = [
            r for r in compute_speed.calculation_eligible_rows(compute_speed.valid_rows(rows))
            if compute_speed.tournament_id(r["tourney_name"]) != "paris"
            and compute_speed._row_precedes_target(
                r, target_start,
                precisions.get(compute_speed._source_event_key(r), "tournament_start"),
                None,
            )
        ]
        self.assertEqual(["20260925", "20260928"], sorted(r["tourney_date"] for r in profile_rows))
        with patch.object(compute_speed, "_prior_year_rows", return_value=[]):
            anchor_rows, anchor_mode, anchor_scores = compute_speed._chronological_normalisation_anchor_rows(
                2026, rows, "paris", target_start, profiles={}, tour_rate=0.08,
            )
        self.assertEqual([], anchor_rows)
        self.assertEqual("no_completed_event_anchor", anchor_mode)

    def test_missing_stat_match_prevents_partial_event_from_becoming_anchor(self):
        def row(day, valid=True):
            return {
                "tourney_id": "2026-1536",
                "tourney_name": "Madrid Masters",
                "tourney_level": "M",
                "surface": "Hard",
                "tourney_date": day,
                "winner_id": "p1",
                "loser_id": "p2",
                "winner_name": "Player One",
                "loser_name": "Player Two",
                "w_svpt": 100 if valid else "",
                "l_svpt": 100 if valid else "",
                "w_ace": 8 if valid else "",
                "l_ace": 8 if valid else "",
            }
        rows = [
            row("20260925"),
            row("20260928"),
            row("20260930", valid=False),  # Later match has no stats but still proves the event is partial.
            {
                "tourney_id": "2026-414",
                "tourney_name": "Paris Masters",
                "tourney_level": "M",
                "surface": "Hard",
                "tourney_date": "20261001",
                "winner_id": "p3", "loser_id": "p4",
                "winner_name": "Player Three", "loser_name": "Player Four",
                "w_svpt": 100, "l_svpt": 100, "w_ace": 8, "l_ace": 8,
            },
        ]
        with patch.object(compute_speed, "_prior_year_rows", return_value=[]):
            anchor_rows, mode, anchor_scores = compute_speed._chronological_normalisation_anchor_rows(
                2026, rows, "paris", date(2026, 10, 1), profiles={}, tour_rate=0.08,
            )
        self.assertEqual([], anchor_rows)
        self.assertEqual("no_completed_event_anchor", mode)

    def test_normalisation_anchor_rows_match_stable_cohort_when_available(self):
        rows = []
        for event, count in (("Stockholm", 5), ("Rome Masters", 10)):
            for _ in range(count):
                rows.append({
                    "tourney_name": event,
                    "tourney_level": "M" if event == "Rome Masters" else "250",
                    "surface": "Hard",
                    "tourney_date": "20260901",
                    "winner_id": f"{event}-winner",
                    "loser_id": f"{event}-loser",
                    "winner_name": f"{event} Winner",
                    "loser_name": f"{event} Loser",
                    "w_svpt": 100,
                    "l_svpt": 100,
                    "w_ace": 8,
                    "l_ace": 8,
                })
        def fake_clusters(event_rows, profiles, tour_rate):
            return [[0.8] * (len(event_rows) * 2)]
        with patch.object(compute_speed, "event_match_ratio_clusters", side_effect=fake_clusters):
            scores = compute_speed._normalisation_anchor_event_scores(rows, {}, 0.08)
        self.assertEqual({"rome"}, set(scores))
        used_rows = compute_speed._normalisation_rows_for_scored_events(rows, scores)
        self.assertEqual(10, len(used_rows))
        self.assertEqual({"Rome Masters"}, {row["tourney_name"] for row in used_rows})

    def test_tml_final_round_date_proves_event_completion_without_level_window(self):
        event_rows = [
            {
                "tourney_name": "Adelaide",
                "tourney_level": "250",
                "tourney_date": "20260112",
                "round": "R32",
                "score": "6-4 6-4",
            },
            {
                "tourney_name": "Adelaide",
                "tourney_level": "250",
                "tourney_date": "20260115",
                "round": "SF",
                "score": "6-4 6-4",
            },
            {
                "tourney_name": "Adelaide",
                "tourney_level": "250",
                "tourney_date": "20260117",
                "round": "F",
                "score": "6-4 6-4",
            },
        ]
        # TML match-day timestamps establish the final rubber's venue-local day.
        self.assertTrue(
            compute_speed._event_completion_precedes_target(
                event_rows, date(2026, 1, 21), None, match_day_precision=True,
            )
        )
        # The final round missing a result does not prove completion.
        incomplete = [{**row, "score": ""} if row["round"] == "F" else row for row in event_rows]
        self.assertFalse(
            compute_speed._event_completion_precedes_target(
                incomplete, date(2026, 1, 21), None, match_day_precision=True,
            )
        )
        # A final on the target's local day is not proven earlier without a match clock.
        self.assertFalse(
            compute_speed._event_completion_precedes_target(
                event_rows, date(2026, 1, 17), None, match_day_precision=True,
            )
        )


    def test_confirmed_event_end_date_proves_anchor_completion_but_provisional_end_does_not(self):
        event_rows = [
            {
                "tourney_id": "2026-1536",
                "tourney_name": "Madrid Masters",
                "tourney_level": "M",
                "tourney_date": "20260925",
                "actual_event_end_date_utc": "2026-09-30",
            },
            {
                "tourney_id": "2026-1536",
                "tourney_name": "Madrid Masters",
                "tourney_level": "M",
                "tourney_date": "20260928",
                "actual_event_end_date_utc": "2026-09-30",
            },
        ]
        self.assertTrue(
            compute_speed._event_completion_precedes_target(event_rows, date(2026, 10, 3), None)
        )
        provisional = [
            {
                **r, "actual_event_end_date_utc": "", "event_end_date_utc": "2026-09-30",
                "event_status": "completed", "end_date_provisional": True,
            }
            for r in event_rows
        ]
        self.assertFalse(
            compute_speed._event_completion_precedes_target(provisional, date(2026, 10, 3), None)
        )


class StrictOfficialChronologyTests(unittest.TestCase):
    def test_only_whole_actual_event_periods_completed_before_target_train_profiles(self):
        def record(event_id, tournament_id, source_id, start, end, zone, kind="results_archive", status="actual"):
            return {
                "season": 2026,
                "eventId": event_id,
                "tournamentId": tournament_id,
                "sourceEventIds": [source_id],
                "startDate": start,
                "endDate": end,
                "timeZone": zone,
                "sourceUrl": f"https://www.atptour.com/en/scores/archive/{tournament_id}/1/2026/results",
                "sourceKind": kind,
                "dateStatus": status,
                "verifiedAt": "2026-11-27",
            }

        records = [
            record("2026-madrid", "madrid", "2026-1536", "2026-04-22", "2026-05-03", "Europe/Madrid"),
            record("2026-hongkong", "hongkong", "2026-1537", "2026-04-30", "2026-05-06", "Asia/Hong_Kong"),
            record("2026-rome", "rome", "2026-1538", "2026-05-06", "2026-05-17", "Europe/Rome"),
            record("2026-dallas", "dallas", "2026-1539", "2026-05-01", "2026-05-07",
                   "America/Chicago", "calendar", "scheduled"),
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "periods.json"
            path.write_text(json.dumps({"schemaVersion": 1, "records": records}), encoding="utf-8")
            registry = load_event_periods(path)

        def match(name, source_id):
            return {
                "tourney_id": source_id,
                "tourney_name": name,
                "tourney_level": "M",
                "surface": "Hard",
                "tourney_date": "20260501",
                "winner_id": "p1",
                "loser_id": "p2",
                "winner_name": "Player One",
                "loser_name": "Player Two",
                "score": "6-3 6-4",
                "w_svpt": 100,
                "l_svpt": 100,
                "w_ace": 8,
                "l_ace": 8,
            }

        rows = [
            match("Madrid Masters", "2026-1536"),
            match("Hong Kong", "2026-1537"),
            match("Rome Masters", "2026-1538"),
            match("Dallas Open", "2026-1539"),
        ]
        target_rows = [rows[2]]
        target_period = period_for_rows(target_rows, 2026, registry, expected_tournament_id="rome")
        self.assertIsNotNone(target_period)

        training = compute_speed._strict_completed_event_rows(2026, rows, target_period, registry)
        self.assertEqual({"Madrid Masters"}, {row["tourney_name"] for row in training})
        self.assertNotIn("Hong Kong", {row["tourney_name"] for row in training})
        self.assertNotIn("Rome Masters", {row["tourney_name"] for row in training})
        self.assertNotIn("Dallas Open", {row["tourney_name"] for row in training})

    def test_official_period_mapping_must_match_app_tournament_identity(self):
        record = {
            "season": 2026,
            "eventId": "2026-madrid",
            "tournamentId": "madrid",
            "sourceEventIds": ["2026-1536"],
            "startDate": "2026-04-22",
            "endDate": "2026-05-03",
            "timeZone": "Europe/Madrid",
            "sourceUrl": "https://www.atptour.com/en/scores/archive/madrid/1/2026/results",
            "sourceKind": "results_archive",
            "dateStatus": "actual",
            "verifiedAt": "2026-11-27",
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "periods.json"
            path.write_text(json.dumps({"schemaVersion": 1, "records": [record]}), encoding="utf-8")
            registry = load_event_periods(path)
        row = {
            "tourney_id": "2026-1536",
            "tourney_name": "Rome Masters",
        }
        self.assertIsNone(compute_speed._official_period_for_event_rows(2026, [row], registry))

    def test_strict_normalisation_has_no_target_self_fallback(self):
        target = {
            "season": 1991,
            "eventId": "1991-target",
            "startDate": "1991-02-01",
            "endDate": "1991-02-07",
            "_start_utc": datetime(1991, 2, 1, tzinfo=timezone.utc),
        }
        with patch.object(compute_speed, "_strict_completed_event_rows", return_value=[]), \
             patch.object(compute_speed, "_normalisation_anchor_event_scores", return_value={}):
            rows, mode, scores = compute_speed._strict_normalisation_anchor_rows(
                1991, [], target, {}, 0.08, {"by_source_id": {}},
            )
        self.assertEqual([], rows)
        self.assertEqual("no_completed_official_event_anchor", mode)
        self.assertEqual({}, scores)


    def test_strict_profile_history_diagnostics_use_the_strict_source_cache(self):
        compute_speed._STRICT_PROFILE_MATCH_COUNTS.clear()
        source_rows = [
            {"tourney_id":"1991-1", "tourney_name":"A", "tourney_level":"M"},
            {"tourney_id":"1991-2", "tourney_name":"B", "tourney_level":"250"},
        ]
        with (
            patch.object(compute_speed, "_strict_season_rows", return_value=[{"source":"1991"}]),
            patch.object(compute_speed, "_strict_completed_event_rows", return_value=source_rows),
            patch.object(compute_speed, "player_rates", return_value={}),
        ):
            compute_speed.build_live_profiles(
                1992,
                {},
                strict_target_period={
                    "season":1992,
                    "eventId":"1992-target",
                    "_start_utc":datetime(1992, 1, 1, tzinfo=timezone.utc),
                    "_event_keys":set(),
                },
                event_period_registry={"by_source_id":{}},
            )
        self.assertEqual(2, compute_speed._STRICT_PROFILE_MATCH_COUNTS[1991])
        compute_speed._STRICT_PROFILE_MATCH_COUNTS.clear()





class NextGenSourceRowTests(unittest.TestCase):
    @staticmethod
    def rows(count=15, year=2026):
        return [
            {
                "tourney_id": f"{year}-7696",
                "tourney_name": "Next Gen ATP Finals",
                "tourney_level": "A",
                "surface": "Hard",
                "tourney_date": f"{year}1209",
                "match_num": str(number),
                "winner_id": f"winner-{number}",
                "winner_name": f"Winner {number}",
                "loser_id": f"loser-{number}",
                "loser_name": f"Loser {number}",
                "score": "4-3 4-3 4-3",
                "w_ace": "5",
                "l_ace": "4",
                "w_svpt": "50",
                "l_svpt": "48",
            }
            for number in range(1, count + 1)
        ]

    @staticmethod
    def csv_payload(rows):
        output = io.StringIO()
        fields = list(rows[0])
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
        return output.getvalue().encode("utf-8")

    def test_only_a_complete_fifteen_match_nextgen_draw_is_kept(self):
        rows = self.rows()
        completed = compute_speed.completed_nextgen_source_rows(rows, 2026)
        self.assertEqual(15, len(completed))
        self.assertEqual(
            {str(number) for number in range(1, 16)},
            {row["match_num"] for row in completed},
        )
        self.assertEqual([], compute_speed.completed_nextgen_source_rows(rows[:4], 2026))
        self.assertEqual([], compute_speed.completed_nextgen_source_rows(rows[:14], 2026))

    def test_unverified_source_id_or_unrecognised_event_name_is_not_accepted(self):
        rows = self.rows()
        rows[0]["tourney_id"] = "2026-7697"
        self.assertEqual([], compute_speed.completed_nextgen_source_rows(rows, 2026))

        rows = self.rows()
        rows[0]["tourney_name"] = "Some Other Tournament"
        self.assertEqual([], compute_speed.completed_nextgen_source_rows(rows, 2026))

    def test_nextgen_ongoing_rows_merge_into_the_annual_snapshot_without_duplicates(self):
        annual = self.rows()[:4]
        ongoing = self.rows()
        ongoing[0]["w_ace"] = "8"
        ongoing[0]["w_svpt"] = "52"
        merged, added = compute_speed.merge_source_rows(annual, ongoing)
        complete = compute_speed.completed_nextgen_source_rows(merged, 2026)

        self.assertEqual(11, added)
        self.assertEqual(15, len(merged))
        self.assertEqual(15, len(complete))
        self.assertEqual("8", next(row for row in merged if row["match_num"] == "1")["w_ace"])

    def test_load_merges_a_complete_ongoing_nextgen_draw_and_withholds_a_partial_one(self):
        class Response:
            def __init__(self, payload):
                self.payload = payload

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, traceback):
                return False

            def read(self):
                return self.payload

        year = compute_speed.date.today().year
        rows = self.rows(year=year)
        for annual_rows, ongoing_rows, expected in (
            (rows[:4], rows, 15),
            (rows[:4], rows[:4], 0),
        ):
            with self.subTest(expected=expected), tempfile.TemporaryDirectory() as directory:
                with (
                    patch.object(compute_speed, "CACHE", directory),
                    patch.dict(compute_speed.SOURCE_BY_YEAR, {}, clear=True),
                    patch.dict(compute_speed.SOURCE_METADATA_BY_YEAR, {}, clear=True),
                    patch.object(
                        compute_speed.urllib.request,
                        "urlopen",
                        side_effect=[
                            Response(self.csv_payload(annual_rows)),
                            Response(self.csv_payload(ongoing_rows)),
                        ],
                    ),
                ):
                    loaded = compute_speed.load(year)
                    nextgen_complete = compute_speed.SOURCE_METADATA_BY_YEAR[year]["ongoingNextGen"]["complete"]

                nextgen = [
                    row for row in loaded
                    if compute_speed._is_nextgen_source_row(row, year)
                ]
                self.assertEqual(expected, len(nextgen))
                self.assertEqual(expected == 15, nextgen_complete)

    def test_previous_history_is_required_for_production_writes(self):
        with tempfile.TemporaryDirectory() as temporary:
            missing = Path(temporary) / "missing-speed-history.json"
            with self.assertRaisesRegex(RuntimeError, "restore tools.generated_data_snapshot.py"):
                compute_speed.load_previous_history(missing, required=True)

    def test_previous_history_can_be_optional_for_non_write_usage(self):
        with tempfile.TemporaryDirectory() as temporary:
            missing = Path(temporary) / "missing-speed-history.json"
            self.assertEqual({}, compute_speed.load_previous_history(missing, required=False))

    def test_production_write_rejects_malformed_previous_history(self):
        with tempfile.TemporaryDirectory() as temporary:
            malformed = Path(temporary) / "speed-history.json"
            malformed.write_text(json.dumps({"notSeasons": {}}), encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "malformed"):
                compute_speed.load_previous_history(malformed, required=True)

    def test_nextgen_rows_remain_target_only_and_never_train_standard_profiles(self):
        nextgen = self.rows()
        standard = {
            **nextgen[0],
            "tourney_id": "2026-339",
            "tourney_name": "Brisbane",
            "tourney_level": "250",
            "winner_id": "standard-winner",
            "loser_id": "standard-loser",
        }
        eligible = compute_speed.calculation_eligible_rows(
            compute_speed.valid_rows(nextgen + [standard])
        )
        self.assertEqual([standard], eligible)
        self.assertIn("nextgen", compute_speed.CALC_TARGET_ONLY_EVENT_IDS)


if __name__ == "__main__":
    unittest.main()
