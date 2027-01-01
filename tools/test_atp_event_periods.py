import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from atp_event_periods import (
    EventPeriodError,
    audit_source_coverage,
    completed_before,
    load_event_periods,
    period_for_rows,
)


def record(**updates):
    value = {
        "season": 2026,
        "eventId": "2026-madrid",
        "tournamentId": "madrid",
        "sourceEventIds": ["2026-1536"],
        "startDate": "2026-04-22",
        "endDate": "2026-05-03",
        "timeZone": "Europe/Madrid",
        "sourceUrl": "https://www.atptour.com/en/scores/archive/madrid/1536/2026/results",
        "sourceKind": "results_archive",
        "dateStatus": "actual",
        "verifiedAt": "2026-11-27",
    }
    value.update(updates)
    return value


class OfficialEventPeriodRegistryTests(unittest.TestCase):
    def registry(self, records):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "periods.json"
            path.write_text(json.dumps({"schemaVersion": 1, "records": records}), encoding="utf-8")
            return load_event_periods(path)

    def test_local_event_period_boundaries_convert_to_utc(self):
        registry = self.registry([record()])
        madrid = registry["by_source_id"][(2026, "2026-1536")]
        self.assertEqual(datetime(2026, 4, 21, 22, 0, tzinfo=timezone.utc), madrid["_start_utc"])
        self.assertEqual(datetime(2026, 5, 3, 22, 0, tzinfo=timezone.utc), madrid["_end_utc_exclusive"])

    def test_full_event_must_end_before_target_begins_in_utc(self):
        registry = self.registry([
            record(),
            record(
                eventId="2026-rome", tournamentId="rome", sourceEventIds=["2026-1537"],
                startDate="2026-05-06", endDate="2026-05-17", timeZone="Europe/Rome",
                sourceUrl="https://www.atptour.com/en/scores/archive/rome/416/2026/results",
            ),
        ])
        madrid = registry["by_source_id"][(2026, "2026-1536")]
        rome = registry["by_source_id"][(2026, "2026-1537")]
        self.assertTrue(completed_before(madrid, rome))

        overlap_registry = self.registry([
            record(),
            record(
                eventId="2026-hong-kong", tournamentId="hongkong", sourceEventIds=["2026-7777"],
                startDate="2026-04-30", endDate="2026-05-06", timeZone="Asia/Hong_Kong",
                sourceUrl="https://www.atptour.com/en/scores/archive/hong-kong/7777/2026/results",
            ),
        ])
        self.assertFalse(completed_before(
            overlap_registry["by_source_id"][(2026, "2026-1536")],
            overlap_registry["by_source_id"][(2026, "2026-7777")],
        ))

    def test_scheduled_calendar_event_cannot_train_a_later_rating(self):
        registry = self.registry([
            record(sourceKind="calendar", dateStatus="scheduled"),
            record(
                eventId="2026-rome", tournamentId="rome", sourceEventIds=["2026-1537"],
                startDate="2026-05-06", endDate="2026-05-17", timeZone="Europe/Rome",
                sourceUrl="https://www.atptour.com/en/scores/archive/rome/416/2026/results",
            ),
        ])
        self.assertFalse(completed_before(
            registry["by_source_id"][(2026, "2026-1536")],
            registry["by_source_id"][(2026, "2026-1537")],
        ))

    def test_event_group_requires_every_source_id_to_resolve_to_one_edition(self):
        registry = self.registry([record()])
        rows = [{"tourney_id":"2026-1536"}, {"tourney_id":"2026-1536"}]
        self.assertEqual("2026-madrid", period_for_rows(rows, 2026, registry)["eventId"])
        self.assertIsNone(period_for_rows(rows + [{"tourney_id":"unmapped"}], 2026, registry))

    def test_source_coverage_counts_all_singles_even_without_stats(self):
        registry = self.registry([record()])
        rows = [
            {"tourney_id":"2026-1536", "tourney_level":"M", "winner_name":"A", "loser_name":"B"},
            {"tourney_id":"missing", "tourney_level":"250", "winner_name":"C", "loser_name":"D"},
            {"tourney_id":"doubles", "tourney_level":"M", "winner_name":"A/B", "loser_name":"C/D"},
        ]
        audit = audit_source_coverage(rows, 2026, registry)
        self.assertEqual(2, audit["identifiedSourceEvents"])
        self.assertEqual(1, audit["coveredSourceEvents"])
        self.assertFalse(audit["dateCoverageComplete"])
        self.assertEqual(["missing"], audit["missingSourceEventIds"])


    def test_source_coverage_ignores_unresolved_labels_when_known_identity_agrees(self):
        registry = self.registry([record()])
        rows = [
            {
                "tourney_id": "2026-1536", "tourney_level": "M",
                "winner_name": "A", "loser_name": "B", "app_event_id": "madrid",
            },
            {
                "tourney_id": "2026-1536", "tourney_level": "M",
                "winner_name": "C", "loser_name": "D", "app_event_id": None,
            },
        ]

        audit = audit_source_coverage(
            rows, 2026, registry, tournament_id_resolver=lambda row: row["app_event_id"],
        )

        self.assertTrue(audit["dateCoverageComplete"])
        self.assertEqual(1, audit["coveredSourceEvents"])
        self.assertEqual([], audit["missingSourceEventIds"])

    def test_source_coverage_rejects_conflicting_known_app_identities(self):
        registry = self.registry([record()])
        rows = [
            {
                "tourney_id": "2026-1536", "tourney_level": "M",
                "winner_name": "A", "loser_name": "B", "app_event_id": "madrid",
            },
            {
                "tourney_id": "2026-1536", "tourney_level": "M",
                "winner_name": "C", "loser_name": "D", "app_event_id": "rome",
            },
        ]

        audit = audit_source_coverage(
            rows, 2026, registry, tournament_id_resolver=lambda row: row["app_event_id"],
        )

        self.assertFalse(audit["dateCoverageComplete"])
        self.assertEqual(
            ["2026-1536 (multiple app event identities)"],
            audit["missingSourceEventIds"],
        )


    def test_multi_location_period_uses_conservative_worldwide_utc_envelope(self):
        registry = self.registry([record(
            timeZone="MULTI_LOCATION",
            startDate="2026-02-05",
            endDate="2026-02-08",
        )])
        period = registry["by_source_id"][(2026, "2026-1536")]
        self.assertEqual(datetime(2026, 2, 4, 10, 0, tzinfo=timezone.utc), period["_start_utc"])
        self.assertEqual(datetime(2026, 2, 9, 12, 0, tzinfo=timezone.utc), period["_end_utc_exclusive"])

    def test_multi_location_overlap_is_conservative_across_extreme_timezones(self):
        registry = self.registry([
            record(
                timeZone="MULTI_LOCATION",
                startDate="2026-02-05",
                endDate="2026-02-08",
            ),
            record(
                eventId="2026-target",
                tournamentId="rome",
                sourceEventIds=["2026-target"],
                startDate="2026-02-09",
                endDate="2026-02-15",
                timeZone="Europe/Rome",
                sourceUrl="https://www.atptour.com/en/scores/archive/rome/416/2026/results",
            ),
        ])
        source = registry["by_source_id"][(2026, "2026-1536")]
        target = registry["by_source_id"][(2026, "2026-target")]
        # The multi-location stage could run as late as 12:00 UTC on 9 February,
        # after the Rome target's earliest possible start that same day.
        self.assertFalse(completed_before(source, target))

    def test_davis_cup_is_outside_standard_atp_coverage_unless_explicitly_requested(self):
        rows = [
            {"tourney_id": "2026-1536", "tourney_level": "250", "winner_name": "A", "loser_name": "B"},
            {"tourney_id": "dc", "tourney_level": "D", "winner_name": "C", "loser_name": "D"},
        ]
        registry = self.registry([record()])
        normal = audit_source_coverage(rows, 2026, registry)
        self.assertEqual(1, normal["identifiedSourceEvents"])
        self.assertTrue(normal["dateCoverageComplete"])
        strict_davis = audit_source_coverage(rows, 2026, registry, include_davis_cup=True)
        self.assertEqual(2, strict_davis["identifiedSourceEvents"])
        self.assertFalse(strict_davis["dateCoverageComplete"])
        self.assertEqual(["dc"], strict_davis["missingSourceEventIds"])

    def test_2026_davis_cup_final8_ties_share_the_verified_official_period(self):
        source_ids = [
            "2026-M-DC-2026-FLS-M-ITA-CZE-01",
            "2026-M-DC-2026-FLS-M-GBR-ESP-01",
            "2026-M-DC-2026-FLS-M-ITA-ESP-01",
        ]
        registry = load_event_periods()
        periods = [registry["by_source_id"][(2026, source_id)] for source_id in source_ids]

        self.assertEqual(1, len({period["eventId"] for period in periods}))
        for period in periods:
            self.assertEqual("daviscupfinal8", period["tournamentId"])
            self.assertEqual("2026-11-23", period["startDate"])
            self.assertEqual("2026-11-29", period["endDate"])
            self.assertEqual("Europe/Rome", period["timeZone"])
            self.assertEqual("results_archive", period["sourceKind"])
            self.assertEqual("actual", period["dateStatus"])

        grouped = period_for_rows(
            [{"tourney_id": source_id} for source_id in source_ids],
            2026,
            registry,
            expected_tournament_id="daviscupfinal8",
        )
        self.assertIsNotNone(grouped)
        self.assertEqual("daviscupfinal8", grouped["tournamentId"])
        self.assertEqual(sorted(source_ids), grouped["sourceEventIds"])


    def test_2026_nextgen_period_is_registered_as_an_actual_atp_results_event(self):
        registry = load_event_periods()
        period = registry["by_source_id"][(2026, "2026-7696")]

        self.assertEqual("nextgen", period["tournamentId"])
        self.assertEqual("2026-12-09", period["startDate"])
        self.assertEqual("2026-12-13", period["endDate"])
        self.assertEqual("Europe/Rome", period["timeZone"])
        self.assertEqual("results_archive", period["sourceKind"])
        self.assertEqual("actual", period["dateStatus"])

        rows = [{
            "tourney_id": "2026-7696",
            "tourney_level": "A",
            "winner_name": "Martin Landaluce",
            "loser_name": "Darwin Blanch",
        }]
        coverage = audit_source_coverage(
            rows,
            2026,
            registry,
            tournament_id_resolver=lambda row: "nextgen",
            require_actual=True,
        )
        self.assertTrue(coverage["dateCoverageComplete"])
        self.assertEqual(1, coverage["coveredSourceEvents"])


    def test_official_supporting_source_is_preserved_and_host_checked(self):
        supporting_url = (
            "https://www.itftennis.com/en/tournament/world-team-cup/ger/1999/"
            "m-tc-1999/draws-and-results/"
        )
        registry = self.registry([record(
            supportingSourceUrl=supporting_url,
            dateEvidenceNote="ATP end-date field is malformed; ITF confirms the event window.",
        )])
        period = registry["by_source_id"][(2026, "2026-1536")]
        self.assertEqual(supporting_url, period["supportingSourceUrl"])

        with self.assertRaises(EventPeriodError):
            self.registry([record(
                supportingSourceUrl="https://example.com/not-an-official-source",
                dateEvidenceNote="not trusted",
            )])
        with self.assertRaises(EventPeriodError):
            self.registry([record(supportingSourceUrl=supporting_url)])

    def test_duplicate_source_ids_and_unknown_timezones_are_rejected(self):
        with self.assertRaises(EventPeriodError):
            self.registry([
                record(),
                record(eventId="other", sourceEventIds=["2026-1536"]),
            ])
        with self.assertRaises(EventPeriodError):
            self.registry([record(timeZone="Mars/Olympus")])

    def test_empty_registry_can_be_loaded_but_not_used_for_production(self):
        registry = self.registry([])
        self.assertEqual([], registry["records"])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "periods.json"
            path.write_text('{"schemaVersion":1,"records":[]}', encoding="utf-8")
            with self.assertRaises(EventPeriodError):
                load_event_periods(path, require_non_empty=True)


    def test_2026_zero_padded_archive_ids_resolve_to_verified_event_periods(self):
        expected_tournaments = {
            "2026-0301": "auckland",
            "2026-0308": "munich",
            "2026-0322": "geneva",
            "2026-0336": "hongkong",
            "2026-0339": "brisbane",
            "2026-0360": "marrakech",
            "2026-0375": "montpellier",
            "2026-0403": "miami",
            "2026-0404": "indianwells",
            "2026-0407": "rotterdam",
            "2026-0410": "montecarlo",
            "2026-0414": "hamburg",
            "2026-0416": "rome",
            "2026-0424": "dallas",
            "2026-0425": "barcelona",
            "2026-0451": "doha",
            "2026-0495": "dubai",
            "2026-0499": "delraybeach",
            "2026-0506": "buenosaires",
            "2026-0717": "houston",
            "2026-0807": "acapulco",
        }
        registry = load_event_periods()
        rows = []
        for source_id, tournament_id in expected_tournaments.items():
            period = registry["by_source_id"].get((2026, source_id))
            self.assertIsNotNone(period, source_id)
            self.assertEqual(tournament_id, period["tournamentId"], source_id)
            self.assertEqual("results_archive", period["sourceKind"], source_id)
            self.assertEqual("actual", period["dateStatus"], source_id)
            rows.append({
                "tourney_id": source_id,
                "tourney_level": "A",
                "winner_name": "Winner",
                "loser_name": "Loser",
                "app_event_id": tournament_id,
            })

        coverage = audit_source_coverage(
            rows,
            2026,
            registry,
            tournament_id_resolver=lambda row: row["app_event_id"],
            require_actual=True,
        )

        self.assertTrue(coverage["dateCoverageComplete"], coverage["missingSourceEventIds"])
        self.assertEqual(21, coverage["identifiedSourceEvents"])
        self.assertEqual(21, coverage["coveredSourceEvents"])
        self.assertEqual(21, coverage["actualResultsArchivePeriods"])
        self.assertEqual([], coverage["missingSourceEventIds"])



if __name__ == "__main__":
    unittest.main()
