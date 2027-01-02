package ink.courtpace.index.core

import ink.courtpace.index.core.live.AtpEvents
import ink.courtpace.index.core.model.Level
import ink.courtpace.index.core.model.LiveEvent
import ink.courtpace.index.core.model.Surface
import ink.courtpace.index.core.model.Tournament
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDate

class AtpEventsTest {
    private val tournaments =
        listOf(
            Tournament("paris", "Paris Masters", "Paris", "FRA", Surface.HARD, true, Level.M1000),
            Tournament("indianwells", "Indian Wells Masters", "Indian Wells", "USA", Surface.HARD, false, Level.M1000),
            Tournament("canada", "Canadian Open", "Toronto", "CAN", Surface.HARD, false, Level.M1000),
            Tournament("brisbane", "Brisbane International", "Brisbane", "AUS", Surface.HARD, false, Level.ATP250),
            Tournament("rolandgarros", "Roland Garros", "Paris", "FRA", Surface.CLAY, false, Level.GS),
            Tournament("nextgen", "Next Gen ATP Finals", "Reggio Calabria", "ITA", Surface.HARD, true, Level.SPECIAL),
            Tournament("unitedcup", "United Cup", "Perth", "AUS", Surface.HARD, false, Level.SPECIAL),
            Tournament("stockholm", "Stockholm Open", "Stockholm", "SWE", Surface.HARD, true, Level.ATP250),
            Tournament("atpfinals", "ATP Finals", "Turin", "ITA", Surface.HARD, true, Level.FINALS),
        )

    @Test
    fun `discovers several current tour events from one score hub snapshot`() {
        val page =
            """
            <a href="https://www.atptour.com/en/scores/current/paris/352/results">Paris</a>
            <a href="/en/scores/current/indian-wells/404/results">Indian Wells</a>
            <a href="/en/scores/current/toronto/421/results">Canada</a>
            <a href="/en/scores/current/brisbane/990/results">Brisbane</a>
            <a href="/en/scores/current/roland-garros/520/results">Roland Garros</a>
            <a href="/en/scores/current/nitto-atp-finals/605/results">ATP Finals</a>
            <a href="/en/scores/current/next-gen-atp-finals/7696/results">Next Gen ATP Finals</a>
            """.trimIndent()

        val found = AtpEvents.fromCurrentScoresPage(page, tournaments, 2026)

        assertEquals(
            listOf("paris", "indianwells", "canada", "brisbane", "rolandgarros", "atpfinals", "nextgen"),
            found.map { it.tournamentId },
        )
        assertEquals(listOf(352, 404, 421, 990, 520, 605, 7696), found.map { it.atpId })
        assertTrue(found.all { it.year == 2026 })
    }

    @Test
    fun `current hub does not revive an ended event beside an active one`() {
        val page =
            """
            <a href="/en/scores/current/paris/352/results">Paris Masters</a>
            <a href="/en/scores/current/stockholm/429/results">Stockholm Open</a>
            """.trimIndent()
        val schedule =
            listOf(
                LiveEvent(
                    t = "paris",
                    s = 2026,
                    status = "in_progress",
                    start = "2026-11-02",
                    end = "2026-11-08",
                ),
                LiveEvent(
                    t = "stockholm",
                    s = 2026,
                    status = "in_progress",
                    start = "2026-11-08",
                    end = "2026-11-14",
                ),
            )

        val found =
            AtpEvents.fromCurrentScoresPage(
                source = page,
                tournaments = tournaments,
                year = 2026,
                liveSchedule = schedule,
                today = LocalDate.of(2026, 11, 9),
            )

        assertEquals(listOf("stockholm"), found.map { it.tournamentId })
        assertEquals(429, found.single().atpId)
    }

    @Test
    fun `a terminal schedule tombstone rejects a stale ATP route without date bounds`() {
        val page = """<a href="/en/scores/current/paris/352/results">Paris Masters</a>"""
        val completed =
            LiveEvent(
                t = "paris",
                s = 2026,
                status = "completed",
            )

        val found =
            AtpEvents.fromCurrentScoresPage(
                source = page,
                tournaments = tournaments,
                year = 2026,
                liveSchedule = listOf(completed),
                today = LocalDate.of(2026, 11, 10),
            )

        assertTrue(found.isEmpty())
    }

    @Test
    fun `ignores unknown routes and does not admit unregistered special formats`() {
        val page =
            """
            /en/scores/current/not-in-our-dataset/1001/results
            """.trimIndent()

        assertTrue(AtpEvents.fromCurrentScoresPage(page, tournaments, 2026).isEmpty())
    }

    @Test
    fun `discovers the explicit ATP United Cup route for the 2027 season`() {
        val page =
            """
            /en/scores/current/united-cup/9900/country-schedule
            """.trimIndent()

        val found = AtpEvents.fromCurrentScoresPage(page, tournaments, 2027)

        assertEquals("unitedcup", found.single().tournamentId)
        assertEquals(9900, found.single().atpId)
        assertEquals(2027, found.single().year)
        assertEquals(
            "https://www.atptour.com/en/scores/current/united-cup/9900/results",
            AtpEvents.resultsUrl(found.single()),
        )
    }

    @Test
    fun `United Cup becomes a live target on its official event window even before hub discovery`() {
        val event =
            LiveEvent(
                t = "unitedcup",
                s = 2027,
                status = "scheduled",
                start = "2027-01-01",
                end = "2027-01-10",
                atpId = 9900,
                slug = "united-cup",
            )

        val beforeStart =
            AtpEvents.scheduledFromSchedule(
                liveSchedule = listOf(event),
                tournaments = tournaments,
                year = 2027,
                today = LocalDate.of(2026, 12, 31),
            )
        val active =
            AtpEvents.scheduledFromSchedule(
                liveSchedule = listOf(event),
                tournaments = tournaments,
                year = 2027,
                today = LocalDate.of(2027, 1, 2),
            )

        assertTrue(beforeStart.isEmpty())
        assertEquals("unitedcup", active.single().tournamentId)
        assertEquals(9900, active.single().atpId)
    }

    @Test
    fun `completed events use their explicit season archive results route`() {
        val stock =
            AtpEvents.Ref(
                tournamentId = "stockholm",
                atpId = 429,
                slug = "stockholm",
                year = 2026,
                completed = true,
            )
        assertEquals(
            "https://www.atptour.com/en/scores/archive/stockholm/429/2026/results",
            AtpEvents.resultsUrl(stock),
        )
    }

    @Test
    fun `2027 Adelaide and Auckland ATP score routes resolve to their catalogue tournaments`() {
        val expandedTournaments =
            tournaments +
                listOf(
                    Tournament("adelaide", "Adelaide International", "Adelaide", "AUS", Surface.HARD, false, Level.ATP250),
                    Tournament("auckland", "ASB Classic", "Auckland", "NZL", Surface.HARD, false, Level.ATP250),
                )
        val page =
            """
            <a href="/en/scores/current/adelaida/8998/results">Adelaide</a>
            <a href="/en/scores/current/stadt/301/results">Auckland</a>
            """.trimIndent()

        val found = AtpEvents.fromCurrentScoresPage(page, expandedTournaments, 2027)

        assertEquals(listOf("adelaide", "auckland"), found.map { it.tournamentId })
        assertEquals(listOf(8998, 301), found.map { it.atpId })
        assertTrue(found.all { it.year == 2027 })
    }

    @Test
    fun `active ATP Finals uses the current results route`() {
        val finals =
            AtpEvents.Ref(
                tournamentId = "atpfinals",
                atpId = 605,
                slug = "nitto-atp-finals",
                year = 2026,
            )
        assertEquals(
            "https://www.atptour.com/en/scores/current/nitto-atp-finals/605/results",
            AtpEvents.resultsUrl(finals),
        )
    }

    @Test
    fun `recent completed Stockholm is queued for rating but excluded from active fallback`() {
        val stock =
            LiveEvent(
                t = "stockholm",
                s = 2026,
                status = "completed",
                start = "2026-11-08",
                end = "2026-11-14",
                atpId = 429,
                slug = "stockholm",
            )
        val older = stock.copy(t = "paris", end = "2026-11-07", atpId = 352, slug = "paris")
        val refs =
            AtpEvents.recentCompletedFromSchedule(
                liveSchedule = listOf(stock, older),
                tournaments = tournaments,
                year = 2026,
                today = LocalDate.of(2026, 11, 15),
            )
        assertEquals(listOf("stockholm"), refs.map { it.tournamentId })
        assertTrue(AtpEvents.fallback(listOf(stock), 2026).isEmpty())
    }

    @Test
    fun `ATP Finals is included when the readable scores hub has not listed its route yet`() {
        val scheduled =
            LiveEvent(
                t = "atpfinals",
                s = 2026,
                status = "scheduled",
                start = "2026-11-15",
                end = "2026-11-22",
                atpId = 605,
                slug = "nitto-atp-finals",
            )
        val refs =
            AtpEvents.scheduledFromSchedule(
                liveSchedule = listOf(scheduled),
                tournaments = tournaments,
                year = 2026,
                today = LocalDate.of(2026, 11, 15),
            )
        assertEquals("atpfinals", refs.single().tournamentId)
    }

    @Test
    fun `Next Gen is date-gated into the live schedule fallback`() {
        val scheduled =
            LiveEvent(
                t = "nextgen",
                s = 2026,
                status = "scheduled",
                start = "2026-12-09",
                end = "2026-12-13",
                atpId = 7696,
                slug = "next-gen-atp-finals",
            )
        val beforeStart =
            AtpEvents.scheduledFromSchedule(
                liveSchedule = listOf(scheduled),
                tournaments = tournaments,
                year = 2026,
                today = LocalDate.of(2026, 12, 8),
            )
        assertTrue(beforeStart.isEmpty())

        val onOpeningDay =
            AtpEvents.scheduledFromSchedule(
                liveSchedule = listOf(scheduled),
                tournaments = tournaments,
                year = 2026,
                today = LocalDate.of(2026, 12, 9),
            )
        assertEquals("nextgen", onOpeningDay.single().tournamentId)
        assertEquals(7696, onOpeningDay.single().atpId)
    }

    @Test
    fun `Next Gen current results route resolves to its format-specific target`() {
        val found =
            AtpEvents.fromCurrentScoresPage(
                source = """/en/scores/current/next-gen-atp-finals/7696/results""",
                tournaments = tournaments,
                year = 2026,
            )
        assertEquals("nextgen", found.single().tournamentId)
        assertEquals(7696, found.single().atpId)
    }

    @Test
    fun `ATP Finals route is discovered as a standard live tour event`() {
        val found =
            AtpEvents.fromCurrentScoresPage(
                source = """/en/scores/current/nitto-atp-finals/605/results""",
                tournaments = tournaments,
                year = 2026,
            )
        assertEquals("atpfinals", found.single().tournamentId)
        assertEquals(605, found.single().atpId)
    }

    @Test
    fun `an expired bundled event is not kept live when hub discovery is empty`() {
        val stale =
            LiveEvent(
                t = "paris",
                s = 2026,
                status = "in_progress",
                end = LocalDate.now().minusDays(1).toString(),
            )
        assertTrue(AtpEvents.fallback(listOf(stale), 2026).isEmpty())
    }

    @Test
    fun `a still-running bundled event remains a fallback`() {
        val active =
            LiveEvent(
                t = "paris",
                s = 2026,
                status = "in_progress",
                end = LocalDate.now().plusDays(1).toString(),
            )
        assertEquals("paris", AtpEvents.fallback(listOf(active), 2026).single().tournamentId)
    }

    @Test
    fun `legacy live event metadata remains a fallback when the hub is unavailable`() {
        val ref = AtpEvents.forTournament("paris")!!
        assertEquals("paris", ref.tournamentId)
        assertEquals(352, ref.atpId)
        assertEquals("paris", ref.slug)
    }
}
