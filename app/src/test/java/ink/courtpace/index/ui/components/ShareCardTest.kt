package ink.courtpace.index.ui.components

import android.app.Activity
import android.content.Intent
import ink.courtpace.index.core.h2h.H2HComparison
import ink.courtpace.index.core.h2h.H2HMatch
import ink.courtpace.index.core.h2h.H2HPlayer
import ink.courtpace.index.core.h2h.H2HPlayerProfile
import ink.courtpace.index.core.model.Level
import ink.courtpace.index.core.model.Surface
import ink.courtpace.index.core.model.Tournament
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import java.time.LocalDate

@RunWith(RobolectricTestRunner::class)
class ShareCardTest {
    @Test
    fun formatsTournamentSummaryWithCpiAndLiveSpeed() {
        val tournament =
            Tournament(
                id = "indianwells",
                name = "Indian Wells",
                city = "Indian Wells",
                country = "USA",
                surface = Surface.HARD,
                indoor = false,
                level = Level.M1000,
                altitudeM = 34,
            )
        val summary =
            formatTournamentShareSummary(
                tournament = tournament,
                season = 2026,
                cpi = 31.4,
                cpiSeason = 2025,
                speed = 0.89,
                speedSource = "live",
            )
        assertTrue(summary.contains("Indian Wells (2026)"))
        assertTrue(summary.contains("CPI (2025): 31.4"))
        assertTrue(summary.contains("Surface Speed (2026): 0.89 (LIVE)"))
        assertTrue(summary.contains("Altitude: 34 m"))
        assertTrue(summary.contains("Shared from Court Pace Index"))
    }

    @Test
    fun formatsH2HSummaryWithScorelineAndSets() {
        val p1 = H2HPlayer(id = "sinner", name = "Jannik Sinner", country = "ITA")
        val p2 = H2HPlayer(id = "alcaraz", name = "Carlos Alcaraz", country = "ESP")
        val meeting =
            H2HMatch(
                id = "m1",
                eventId = "rg",
                eventName = "Roland Garros",
                date = LocalDate.of(2024, 6, 7),
                year = 2024,
                surface = "Clay",
                teamEvent = false,
                round = "SF",
                level = "G",
                winnerId = p2.id,
                winnerName = p2.name,
                loserId = p1.id,
                loserName = p1.name,
                score = "2-6 6-3 3-6 6-4 6-3",
            )
        val comparison =
            H2HComparison(
                player1 = H2HPlayerProfile(p1, null, 191, 1, null, 1, true, listOf(meeting)),
                player2 = H2HPlayerProfile(p2, null, 183, 2, null, 1, true, listOf(meeting)),
                meetings = listOf(meeting),
                fetchedAt = LocalDate.of(2026, 1, 1),
            )
        val summary = formatH2HShareSummary(comparison)
        assertTrue(summary.contains("Jannik Sinner vs Carlos Alcaraz — Head-to-Head"))
        assertTrue(summary.contains("Match record: 0–1 (1 meetings)"))
        assertTrue(summary.contains("Sets: 2–3"))
        assertTrue(summary.contains("Roland Garros"))
    }

    @Test
    fun rendersPngBitmapsForTournamentAndH2hCards() {
        val tournament =
                Tournament(
                    id = "indianwells",
                    name = "Indian Wells",
                    city = "Indian Wells",
                    country = "USA",
                    surface = Surface.HARD,
                    indoor = false,
                    level = Level.M1000,
                )
        val tournamentBitmap = renderTournamentShareBitmap(tournament, 2026, 31.4, 2025, 0.89, "live")
        assertEquals(1080, tournamentBitmap.width)
        assertEquals(640, tournamentBitmap.height)
        assertTrue(tournamentBitmap.getPixel(10, 10) != 0)

        val first = H2HPlayer("sinner", "Jannik Sinner", "ITA")
        val second = H2HPlayer("alcaraz", "Carlos Alcaraz", "ESP")
        val comparison =
            H2HComparison(
                player1 = H2HPlayerProfile(first, null, 191, 1, null, 1, true, emptyList()),
                    player2 = H2HPlayerProfile(second, null, 183, 2, null, 1, true, emptyList()),
                    meetings = emptyList(),
                    fetchedAt = LocalDate.of(2026, 12, 24),
                )
        val h2hBitmap = renderH2HShareBitmap(comparison)
        assertEquals(1080, h2hBitmap.width)
        assertEquals(640, h2hBitmap.height)
        assertTrue(h2hBitmap.getPixel(10, 10) != 0)
    }

    @Test
    fun sharesAFileProviderPngWithFallbackText() {
        val activity = Robolectric.buildActivity(Activity::class.java).setup().get()
        val tournament =
            Tournament(
                id = "indianwells",
            name = "Indian Wells",
            city = "Indian Wells",
            country = "USA",
            surface = Surface.HARD,
            indoor = false,
            level = Level.M1000,
        )
        shareTournamentCard(activity, tournament, 2026, 31.4, 2025, 0.89, "live")
        val chooser = shadowOf(activity).nextStartedActivity
        assertEquals(Intent.ACTION_CHOOSER, chooser.action)
        val sendIntent = requireNotNull(chooser.getParcelableExtra<Intent>(Intent.EXTRA_INTENT))
        assertEquals("image/png", sendIntent.type)
        assertNotNull(sendIntent.getParcelableExtra<android.net.Uri>(Intent.EXTRA_STREAM))
        assertNotNull(sendIntent.getStringExtra(Intent.EXTRA_TEXT))
    }
}

