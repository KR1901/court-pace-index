package ink.courtpace.index.data

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class AtpWebReaderTest {
    @Test
    fun `allows HTTPS ATP hosts and subdomains`() {
        listOf(
            "https://atptour.com/en/scores/current",
            "https://www.atptour.com/en/scores/current",
            "https://stats.atptour.com/match-stats",
        ).forEach { url ->
            assertTrue(url, AtpWebReader.isAllowedAtpUrl(url))
        }
    }

    @Test
    fun `rejects non HTTPS schemes and lookalike hosts`() {
        listOf(
            "http://www.atptour.com/en/scores/current",
            "https://atptour.com.evil.example/path",
            "https://evil-atptour.com/path",
            "https://notatptour.com/path",
            "file:///data/local/file.html",
            "intent://www.atptour.com/path",
            "javascript:alert(1)",
        ).forEach { url ->
            assertFalse(url, AtpWebReader.isAllowedAtpUrl(url))
        }
    }

    @Test
    fun `rejects missing and malformed URLs`() {
        assertFalse(AtpWebReader.isAllowedAtpUrl(null))
        assertFalse(AtpWebReader.isAllowedAtpUrl(""))
        assertFalse(AtpWebReader.isAllowedAtpUrl("not a URL"))
    }
}
