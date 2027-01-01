import unittest

from davis_cup_policy import (
    TML_DAVIS_CUP_SOURCE,
    public_davis_cup_provenance,
)


class PublicDavisCupProvenanceTests(unittest.TestCase):
    def test_preserves_season_sources_and_phase_coverage(self):
        coverage = {
            "source": TML_DAVIS_CUP_SOURCE,
            "validatedSource": True,
            "phases": {
                "restOfDavisCup": {"completedWithValidServeStats": 12},
                "final8": {"completedWithValidServeStats": 6},
            },
        }
        history = {
            "season_sources": {
                "2026": TML_DAVIS_CUP_SOURCE,
                "2027": "Jeff Sackmann ATP archive",
            },
            "davis_cup_coverage": {"2026": coverage},
        }

        result = public_davis_cup_provenance(history)

        self.assertEqual(result["seasonSources"]["2026"], TML_DAVIS_CUP_SOURCE)
        self.assertEqual(result["seasonSources"]["2027"], "Jeff Sackmann ATP archive")
        self.assertEqual(result["coverage"]["2026"], coverage)

    def test_malformed_or_missing_history_returns_empty_metadata(self):
        self.assertEqual(
            public_davis_cup_provenance(None),
            {"seasonSources": {}, "coverage": {}},
        )
        self.assertEqual(
            public_davis_cup_provenance({
                "season_sources": [],
                "davis_cup_coverage": "invalid",
            }),
            {"seasonSources": {}, "coverage": {}},
        )


if __name__ == "__main__":
    unittest.main()
