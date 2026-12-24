package ink.courtpace.index.core.h2h

import org.junit.Assert.assertEquals
import org.junit.Test

class RecentRivalriesCodecTest {
    @Test
    fun roundTripsNamesWithSeparatorsAndNewlines() {
        val pairs =
                listOf(
                H2HPlayer("player|1", "First|Name\nSecond line", "IT|A") to
                H2HPlayer("player2", "Second Player", null),
                )
        assertEquals(pairs, RecentRivalriesCodec.decode(RecentRivalriesCodec.encode(pairs)))
    }

    @Test
    fun readsLegacyPreferencesWithoutLosingSavedPairs() {
        val legacy = "sinner|Jannik Sinner|ITA|alcaraz|Carlos Alcaraz|ESP"
        val expected =
            listOf(
                H2HPlayer("sinner", "Jannik Sinner", "ITA") to
                    H2HPlayer("alcaraz", "Carlos Alcaraz", "ESP"),
            )
        assertEquals(expected, RecentRivalriesCodec.decode(legacy))
    }

    @Test
    fun limitsRestoredPairs() {
        val pairs =
            (1..7).map { index ->
                H2HPlayer("a$index", "Player A$index") to H2HPlayer("b$index", "Player B$index")
            }
        assertEquals(5, RecentRivalriesCodec.decode(RecentRivalriesCodec.encode(pairs)).size)
    }
}

