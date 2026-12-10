package ink.courtpace.index.core.playerstats

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class PlayerStatsLiveUpdaterSecurityTest {
    @Test
    fun `allows the HTTPS manifest and provider data paths`() {
        assertTrue(
            PlayerStatsLiveUpdater.isAllowedRequestUrl(
                "https://stats.tennismylife.org/api/data-files",
            ),
        )
        assertTrue(
            PlayerStatsLiveUpdater.isAllowedSourceUrl(
                "https://stats.tennismylife.org/data/2026.csv",
            ),
        )
        assertTrue(
            PlayerStatsLiveUpdater.isAllowedSourceUrl(
                "https://stats.tennismylife.org/data/atp_quali/2026_atp_quali.csv",
            ),
        )
    }

    @Test
    fun `rejects insecure and lookalike provider URLs`() {
        listOf(
            "http://stats.tennismylife.org/data/2026.csv",
            "https://stats.tennismylife.org.evil.example/data/2026.csv",
            "https://evil-stats.tennismylife.org/data/2026.csv",
            "https://example.org/data/2026.csv",
            "file:///data/2026.csv",
        ).forEach { url ->
            assertFalse(url, PlayerStatsLiveUpdater.isAllowedRequestUrl(url))
            assertFalse(url, PlayerStatsLiveUpdater.isAllowedSourceUrl(url))
        }
    }

    @Test
    fun `rejects paths outside the manifest and data endpoints`() {
        listOf(
            "https://stats.tennismylife.org/",
            "https://stats.tennismylife.org/api/other",
            "https://stats.tennismylife.org/data-backup/2026.csv",
        ).forEach { url ->
            assertFalse(url, PlayerStatsLiveUpdater.isAllowedRequestUrl(url))
            assertFalse(url, PlayerStatsLiveUpdater.isAllowedSourceUrl(url))
        }
    }
}
