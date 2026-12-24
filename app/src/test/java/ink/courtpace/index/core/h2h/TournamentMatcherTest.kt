package ink.courtpace.index.core.h2h

import ink.courtpace.index.core.Datasets
import ink.courtpace.index.core.data.PaceData
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test
import java.time.LocalDate

class TournamentMatcherTest {
    private val data: PaceData = PaceData.parse(Datasets.raw())

    private fun sampleMatch(
        eventName: String,
        year: Int = 2024,
    ): H2HMatch =
        H2HMatch(
            id = "m1",
            eventId = "e1",
            eventName = eventName,
            date = LocalDate.of(year, 6, 1),
            year = year,
            surface = "Hard",
            teamEvent = false,
            round = "F",
            level = "G",
            winnerId = "p1",
            winnerName = "Player One",
            loserId = "p2",
            loserName = "Player Two",
            score = "6-4 6-4",
        )

    @Test
    fun resolvesCanonicalHistoricalAliases() {
        val cases =
            listOf(
                "Roland Garros" to "rolandgarros",
                "French Open" to "rolandgarros",
                "Australian Open" to "ausopen",
                "US Open" to "usopen",
                "Wimbledon" to "wimbledon",
                "Nitto ATP Finals" to "atpfinals",
                "BNP Paribas Open" to "indianwells",
                "Internazionali BNL d'Italia" to "rome",
                "Rogers Cup" to "canada",
                "National Bank Open" to "canada",
                "Western & Southern Open" to "cincinnati",
                "Rolex Paris Masters" to "paris",
            )
        for ((eventName, expectedId) in cases) {
            val resolved = TournamentMatcher.resolveTournamentForMatch(data, sampleMatch(eventName))
            assertNotNull("Expected match for $eventName", resolved)
            assertEquals("Wrong tournament ID for $eventName", expectedId, resolved?.first?.id)
        }
    }

    @Test
    fun doesNotMisrouteAtpCupToTourFinals() {
        val resolved = TournamentMatcher.resolveTournamentForMatch(data, sampleMatch("ATP Cup"))
        assertNotEquals("atpfinals", resolved?.first?.id)
    }

    @Test
    fun ignoresUnknownOrBlankEventNames() {
        assertNull(TournamentMatcher.resolveTournamentForMatch(data, sampleMatch("")))
        assertNull(TournamentMatcher.resolveTournamentForMatch(data, sampleMatch("   ")))
        assertNull(TournamentMatcher.resolveTournamentForMatch(data, sampleMatch("Exhibition Showcase Cup")))
    }

    @Test
    fun normalizesAccentsAndTourPrefixes() {
        assertEquals("rolandgarros", TournamentMatcher.normalizeEventKey("Roland-Garros"))
        assertEquals("paris", TournamentMatcher.normalizeEventKey("ATP Masters 1000 Paris"))
    }
}
