import unittest

from fetch_reference_data import (
    parse_cpi_page,
    parse_ta_year,
    ta_years_to_refresh,
    tournament_lookup,
)


class ReferenceRefreshTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.aliases, cls.exact = tournament_lookup()

    def test_calendar_year_page_not_start_date_determines_season(self):
        html = """
        <html><body><h1>2025 ATP Surface Speed Ratings</h1>
        <table><tr><th>Date</th><th>Tournament</th><th>Surface</th><th>Ace%</th><th>Surface Speed</th></tr>
        <tr><td>30-Dec-2024</td><td>Hong Kong</td><td>Hard</td><td>9.6%</td><td>1.31</td></tr>
        <tr><td>19-Sep-2025</td><td>Laver Cup</td><td>Hard</td><td>5.8%</td><td>0.55</td></tr>
        </table></body></html>
        """
        rows, unmapped = parse_ta_year(html, 2025, self.aliases, self.exact)
        by_id = {row["t"]: row for row in rows}
        self.assertEqual(2025, by_id["hongkong"]["s"])
        self.assertEqual("2024-12-30", by_id["hongkong"]["date"])
        self.assertEqual(2025, by_id["lavercup"]["s"])
        self.assertEqual(0.55, by_id["lavercup"]["speed"])
        self.assertEqual([], unmapped)

    def test_mismatched_ta_page_season_is_rejected(self):
        title_html = """
        <html><head><title>2026 ATP Surface Speed Ratings | Tennis Abstract</title></head>
        <body><table><tr><th>Date</th><th>Tournament</th><th>Surface</th><th>Ace%</th><th>Speed</th></tr>
        <tr><td>05-Jan-2026</td><td>Brisbane</td><td>Hard</td><td>10.0%</td><td>1.01</td></tr>
        </table></body></html>
        """
        with self.assertRaisesRegex(ValueError, "returned season 2026 when 2027 was requested"):
            parse_ta_year(title_html, 2027, self.aliases, self.exact)

        heading_html = """
        <html><body><h1>2026 ATP Surface Speed Ratings</h1>
        <table><tr><th>Date</th><th>Tournament</th><th>Surface</th><th>Ace%</th><th>Speed</th></tr>
        <tr><td>05-Jan-2026</td><td>Brisbane</td><td>Hard</td><td>10.0%</td><td>1.01</td></tr>
        </table></body></html>
        """
        with self.assertRaisesRegex(ValueError, "returned season 2026 when 2027 was requested"):
            parse_ta_year(heading_html, 2027, self.aliases, self.exact)

        conflicting_html = """
        <html><head><title>2027 ATP Surface Speed Ratings</title></head>
        <body><h1>2026 ATP Surface Speed Ratings</h1></body></html>
        """
        with self.assertRaisesRegex(ValueError, "declares conflicting seasons: 2026, 2027"):
            parse_ta_year(conflicting_html, 2027, self.aliases, self.exact)

    def test_tennis_abstract_davis_cup_rows_are_not_used_as_speed_references(self):
        html = """
        <table><tr><th>Date</th><th>Tournament</th><th>Surface</th><th>Ace%</th><th>Speed</th></tr>
        <tr><td>20-May-1991</td><td>Davis Cup</td><td>Clay</td><td>4.1%</td><td>0.65</td></tr>
        <tr><td>22-May-1991</td><td>Roland Garros</td><td>Clay</td><td>7.0%</td><td>1.10</td></tr>
        </table>
        """
        rows, unmapped = parse_ta_year(html, 1991, self.aliases, self.exact)
        self.assertEqual(["rolandgarros"], [row["t"] for row in rows])
        self.assertNotIn("daviscup", {row["t"] for row in rows})
        self.assertEqual([], unmapped)

    def test_existing_ta_snapshot_is_sanitized_without_dropping_other_events(self):
        from fetch_reference_data import remove_excluded_ta_rows

        seasons = {
            "1991": [
                {"t": "daviscup", "s": 1991, "speed": 0.65, "src": "tennisabstract"},
                {"t": "rolandgarros", "s": 1991, "speed": 1.10, "src": "tennisabstract"},
            ],
            "1992": [
                {"t": "daviscup", "s": 1992, "speed": 0.67, "src": "tennisabstract"},
            ],
        }
        removed = remove_excluded_ta_rows(seasons)
        self.assertEqual(2, removed)
        self.assertEqual(["rolandgarros"], [row["t"] for row in seasons["1991"]])
        self.assertNotIn("1992", seasons)

    def test_laver_cup_is_stored_as_two_distinct_seasons(self):
        html_2025 = """
        <table><tr><th>Date</th><th>Tournament</th><th>Surface</th><th>Ace%</th><th>Speed</th></tr>
        <tr><td>19-Sep-2025</td><td>Laver Cup</td><td>Hard</td><td>5.8%</td><td>0.55</td></tr></table>
        """
        html_2026 = """
        <table><tr><th>Date</th><th>Tournament</th><th>Surface</th><th>Ace%</th><th>Speed</th></tr>
        <tr><td>25-Sep-2026</td><td>Laver Cup</td><td>Hard</td><td>4.4%</td><td>0.44</td></tr></table>
        """
        old, _ = parse_ta_year(html_2025, 2025, self.aliases, self.exact)
        new, _ = parse_ta_year(html_2026, 2026, self.aliases, self.exact)
        self.assertEqual((2025, 0.55), (old[0]["s"], old[0]["speed"]))
        self.assertEqual((2026, 0.44), (new[0]["s"], new[0]["speed"]))

    def test_missing_historical_ta_years_are_backfilled_once(self):
        existing = {"2025": [{"t": "brisbane"}], "2026": [{"t": "brisbane"}]}
        years = ta_years_to_refresh(2012, 2026, existing)
        self.assertEqual(list(range(2012, 2027)), years)

    def test_fully_backfilled_ta_snapshot_only_refreshes_recent_two_years(self):
        existing = {str(year): [{"t": "brisbane"}] for year in range(1991, 2027)}
        self.assertEqual([2025, 2026], ta_years_to_refresh(1991, 2026, existing))

    def test_empty_historical_year_is_retried(self):
        existing = {
            **{
                str(year): [{"t": "brisbane"}]
                for year in range(2012, 2027)
                if year != 2012
            },
            "2012": [],
        }
        self.assertEqual([2012, 2025, 2026], ta_years_to_refresh(2012, 2026, existing))

    def test_request_start_year_limits_the_backfill_window(self):
        existing = {"2025": [{"t": "brisbane"}], "2026": [{"t": "brisbane"}]}
        self.assertEqual(
            list(range(2020, 2027)),
            ta_years_to_refresh(2020, 2026, existing),
        )

    def test_historical_ta_event_aliases_are_resolved(self):
        html = """
        <table><tr><th>Date</th><th>Tournament</th><th>Surface</th><th>Ace%</th><th>Speed</th></tr>
        <tr><td>10-Feb-2025</td><td>Marseille</td><td>Hard</td><td>12.3%</td><td>1.05</td></tr>
        <tr><td>13-Oct-2025</td><td>Stockholm</td><td>Hard</td><td>9.1%</td><td>0.90</td></tr>
        <tr><td>17-Dec-2025</td><td>Next Gen Finals</td><td>Hard</td><td>10.2%</td><td>0.81</td></tr>
        </table>
        """
        rows, unmapped = parse_ta_year(html, 2025, self.aliases, self.exact)
        self.assertEqual(
            {"marseille", "stockholm", "nextgen"},
            {row["t"] for row in rows},
        )
        self.assertEqual([], unmapped)

    def test_masters_cup_is_mapped_to_the_atp_finals_tournament(self):
        html = """
        <table><tr><th>Date</th><th>Tournament</th><th>Surface</th><th>Ace%</th><th>Speed</th></tr>
        <tr><td>16-Nov-2008</td><td>Masters Cup</td><td>Hard</td><td>7.2%</td><td>1.02</td></tr>
        </table>
        """
        rows, unmapped = parse_ta_year(html, 2008, self.aliases, self.exact)
        self.assertEqual("atpfinals", rows[0]["t"])
        self.assertEqual(2008, rows[0]["s"])
        self.assertEqual(1.02, rows[0]["speed"])
        self.assertEqual([], unmapped)

    def test_newly_resolvable_historical_labels_trigger_only_their_seasons(self):
        existing = {str(year): [{"t": "brisbane"}] for year in range(1991, 2027)}
        unmapped = {
            "2000": ["Masters Cup"],
            "2008": ["Masters Cup"],
            "2012": ["Non-catalogue event"],
        }
        years = ta_years_to_refresh(
            1991, 2026, existing, unmapped, self.aliases, self.exact
        )
        self.assertEqual([2000, 2008, 2025, 2026], years)

    def test_new_aliases_are_not_refetched_after_their_labels_are_mapped(self):
        existing = {str(year): [{"t": "brisbane"}] for year in range(1991, 2027)}
        unmapped = {"2000": ["Other unmapped event"], "2008": ["Other unmapped event"]}
        years = ta_years_to_refresh(
            1991, 2026, existing, unmapped, self.aliases, self.exact
        )
        self.assertEqual([2025, 2026], years)

    def test_courtspeed_year_columns_are_parsed(self):
        html = """
        <table>
          <tr><th>Tournament</th><th>'16</th><th>'17</th><th>'18</th><th>'19</th><th>'20</th><th>'21</th><th>'22</th><th>'23</th><th>'24</th><th>'25</th><th>'26</th></tr>
          <tr><td>◆Australian Open Aus Open Hard</td><td>–</td><td>42</td><td>–</td><td>–</td><td>43</td><td>50</td><td>–</td><td>–</td><td>–</td><td>–</td><td>–</td></tr>
          <tr><td>Indian Wells Hard</td><td>30</td><td>27.4</td><td>27.9</td><td>32.1</td><td>COVID</td><td>32</td><td>–</td><td>35.4</td><td>36.9</td><td>30.9</td><td>39.3</td></tr>
          <tr><td>Paris Hard indoor</td><td>39.1</td><td>37.5</td><td>34.6</td><td>40.6</td><td>–</td><td>37.1</td><td>37.1</td><td>40.4</td><td>46.6</td><td>35.1</td><td>50</td></tr>
          <tr><td>Rome Clay</td><td>24</td><td>22</td><td>18.9</td><td>–</td><td>–</td><td>–</td><td>–</td><td>28.6</td><td>29.3</td><td>28.9</td><td>25.4</td></tr>
        </table>
        """
        rows = parse_cpi_page(html, self.aliases, self.exact)
        by_key = {(row["t"], row["s"]): row["cpi"] for row in rows}
        self.assertEqual(50.0, by_key[("ausopen", 2021)])
        self.assertEqual(30.9, by_key[("indianwells", 2025)])
        self.assertEqual(50.0, by_key[("paris", 2026)])
        self.assertEqual(24.0, by_key[("rome", 2016)])
        self.assertEqual(22.0, by_key[("rome", 2017)])
        self.assertEqual(18.9, by_key[("rome", 2018)])
        self.assertEqual(28.6, by_key[("rome", 2023)])
        self.assertEqual(29.3, by_key[("rome", 2024)])
        self.assertEqual(28.9, by_key[("rome", 2025)])
        self.assertEqual(25.4, by_key[("rome", 2026)])


if __name__ == "__main__":
    unittest.main()
