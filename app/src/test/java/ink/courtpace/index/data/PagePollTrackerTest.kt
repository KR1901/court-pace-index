package ink.courtpace.index.data

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class PagePollTrackerTest {
    private fun tracker(
        stablePolls: Int = 4,
        minimumWaitMs: Long = 8_000L,
    ) = PagePollTracker(stablePolls, minimumWaitMs, "have been blocked")

    @Test
    fun \`settles after four unchanged comparisons following the first snapshot\`() {
        val tracker = tracker()
        assertEquals(PagePollDecision.Continue, tracker.onSnapshot("<html>ready</html>", 8_000L))

        repeat(3) {
            assertEquals(PagePollDecision.Continue, tracker.onSnapshot("<html>ready</html>", 8_000L))
        }

        assertEquals(
            PagePollDecision.Release("<html>ready</html>"),
            tracker.onSnapshot("<html>ready</html>", 8_000L),
        )
    }

    @Test
    fun \`minimum wait gate remains active after the page becomes stable\`() {
        val tracker = tracker()
        repeat(5) {
            assertEquals(PagePollDecision.Continue, tracker.onSnapshot("same DOM", 7_999L))
        }

        assertEquals(
            PagePollDecision.Release("same DOM"),
            tracker.onSnapshot("same DOM", 8_000L),
        )
    }

    @Test
    fun \`changed snapshots reset the consecutive stability count\`() {
        val tracker = tracker()
        tracker.onSnapshot("A", 8_000L)
        tracker.onSnapshot("A", 8_000L)
        tracker.onSnapshot("A", 8_000L)
        tracker.onSnapshot("B", 8_000L)
        tracker.onSnapshot("B", 8_000L)
        tracker.onSnapshot("B", 8_000L)

        assertEquals(PagePollDecision.Continue, tracker.onSnapshot("B", 8_000L))
        assertEquals(PagePollDecision.Release("B"), tracker.onSnapshot("B", 8_000L))
    }

    @Test
    fun \`blocked marker releases immediately regardless of minimum wait\`() {
        val tracker = tracker()
        assertEquals(
            PagePollDecision.Release("You have been BLOCKED"),
            tracker.onSnapshot("You have been BLOCKED", 100L),
        )
    }

    @Test
    fun \`missing JavaScript snapshots keep polling\`() {
        assertEquals(PagePollDecision.Continue, tracker().onSnapshot(null, 20_000L))
    }

    @Test
    fun \`cancellation claims release and later callbacks cannot clean up twice\`() {
        var cleanupCalls = 0
        var releasedSource: String? = "not released"
        val release =
            ReleaseOnce { source ->
                cleanupCalls += 1
                releasedSource = source
            }

        release.release(null)
        release.release("late successful snapshot")

        assertTrue(release.isReleased)
        assertEquals(1, cleanupCalls)
        assertEquals(null, releasedSource)
    }

    @Test
    fun \`release is not marked complete before the first release call\`() {
        val release = ReleaseOnce { }
        assertFalse(release.isReleased)
        release.release("complete")
        assertTrue(release.isReleased)
    }
}
