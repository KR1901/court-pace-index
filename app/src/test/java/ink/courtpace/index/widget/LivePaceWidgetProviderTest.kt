package ink.courtpace.index.widget

import ink.courtpace.index.core.Datasets
import ink.courtpace.index.core.data.PaceData
import ink.courtpace.index.core.live.CachedLiveRating
import ink.courtpace.index.core.model.LiveEvent
import ink.courtpace.index.core.model.Metric
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDate

class LivePaceWidgetProviderTest {
    private val base = PaceData.parse(Datasets.raw())

    @Test
    fun showsLatestAvailableSeasonCpiWhenNoCurrentLiveRatingExists() {
        val latestCpiSeason =
            requireNotNull(
                base.seasons.lastOrNull { season ->
                    base.entries(season, Metric.CPI).isNotEmpty()
                },
            )

        val summary = buildWidgetSummary(base, emptyList())

        assertNotNull(summary)
        assertEquals("CPI · $latestCpiSeason", summary!!.badge)
        assertTrue(summary.primary.startsWith("Fastest: "))
    }

    @Test
    fun prefersAValidatedCurrentLiveRating() {
        val baseline = requireNotNull(base.dataset.speedBaseline)
        val tournament = base.tournaments.first()
        val activeData =
            PaceData(
                base.dataset.copy(
                    live =
                        listOf(
                            LiveEvent(
                                t = tournament.id,
                                s = baseline.season,
                                end = LocalDate.now().plusDays(1).toString(),
                            ),
                        ),
                ),
            )
        val rating =
            CachedLiveRating(
                tournamentId = tournament.id,
                season = baseline.season,
                speed = 0.94,
                matches = 1,
                aceRate = 0.085,
                asOf = "2026-12-24T10:00:00Z",
                baselineGenerated = baseline.generated,
                discoveredMatches = 1,
                adjustedServerSides = 2,
                totalServerSides = 2,
                aces = 1,
            )
        val summary = buildWidgetSummary(activeData, listOf(rating))
        assertNotNull(summary)
        assertEquals("LIVE · ${baseline.season}", summary!!.badge)
        assertTrue(summary.primary.contains(tournament.name))
        assertTrue(summary.secondary.contains("1 matches completed"))
    }

    @Test
    fun ignoresAStaleBaselineLiveCache() {
        val baseline = requireNotNull(base.dataset.speedBaseline)
        val tournament = base.tournaments.first()
        val activeData =
            PaceData(
                base.dataset.copy(
                    live =
                        listOf(
                            LiveEvent(
                                t = tournament.id,
                                s = baseline.season,
                                end = LocalDate.now().plusDays(1).toString(),
                            ),
                        ),
                ),
            )
        val stale =
            CachedLiveRating(
                tournamentId = tournament.id,
                season = baseline.season,
                speed = 0.94,
                matches = 1,
                aceRate = 0.085,
                asOf = "2026-12-24T10:00:00Z",
                baselineGenerated = "older-baseline",
                discoveredMatches = 1,
                adjustedServerSides = 2,
                totalServerSides = 2,
                aces = 1,
            )
        val summary = buildWidgetSummary(activeData, listOf(stale))
        assertNotNull(summary)
        assertTrue(summary!!.badge.startsWith("CPI · "))
    }
}
