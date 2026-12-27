package ink.courtpace.index.data

import ink.courtpace.index.core.model.Level
import ink.courtpace.index.core.model.LiveEvent
import ink.courtpace.index.core.model.Surface
import ink.courtpace.index.core.model.Tournament
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDate

class AtpLiveClientTest {
    private class FixturePageReader(
        private val page: String?,
    ) : PageSourceReader {
        val requested = mutableListOf<Pair<String, Long>>()

        override suspend fun readPageSource(
            url: String,
            timeoutMs: Long,
        ): String? {
            requested += url to timeoutMs
            return page
        }
    }

    private val tournaments =
        listOf(
            Tournament("paris", "Paris Masters", "Paris", "FRA", Surface.HARD, true, Level.M1000),
            Tournament("stockholm", "Stockholm Open", "Stockholm", "SWE", Surface.HARD, true, Level.ATP250),
        )

    @Test
    fun `discoverEvents uses the ATP hub fixture and reports its readable snapshot`() =
        runBlocking {
            val page =
                """
                <html><body>
                  <a href="/en/scores/current/paris/352/results">Paris Masters</a>
                  <a href="https://www.atptour.com/en/scores/current/stockholm/429/results">Stockholm Open</a>
                </body></html>
                """.trimIndent()
            val reader = FixturePageReader(page)
            val client = AtpLiveClient(reader)
    
            val result =
                client.discoverEvents(
                    tournaments = tournaments,
                    fallback = emptyList(),
                    year = 2026,
                )
    
            assertEquals(listOf("paris", "stockholm"), result.events.map { it.tournamentId })
            assertTrue(result.hubReadable)
            assertEquals(page.toByteArray(Charsets.UTF_8).size, result.pageBytes)
            assertEquals(
                listOf(AtpLiveClient.CURRENT_SCORES_URL to AtpWebReader.PAGE_SOURCE_TIMEOUT_MS),
                reader.requested,
            )
        }

    @Test
    fun `blocked ATP hub uses the explicit bundled fallback events`() =
        runBlocking {
            val reader = FixturePageReader("You have been blocked")
            val client = AtpLiveClient(reader)
            val active =
                LiveEvent(
                    t = "paris",
                    s = 2026,
                    status = "in_progress",
                    start = LocalDate.now().minusDays(1).toString(),
                    end = LocalDate.now().plusDays(2).toString(),
                    atpId = 352,
                    slug = "paris",
                )
    
            val result =
                client.discoverEvents(
                    tournaments = tournaments,
                    fallback = listOf(active),
                    year = 2026,
                )
    
            assertFalse(result.hubReadable)
            assertEquals(listOf("paris"), result.events.map { it.tournamentId })
            assertTrue(result.pageBytes > 0)
        }
}
