package ink.courtpace.index.data

import java.util.concurrent.atomic.AtomicBoolean

/** The only two outcomes needed by the WebView polling loop. */
internal sealed interface PagePollDecision {
    data object Continue : PagePollDecision

    data class Release(
        val source: String?,
    ) : PagePollDecision
}

/**
 * Pure representation of the ATP DOM settling policy.
 *
 * The initial snapshot establishes a baseline. Four subsequent identical comparisons are
 * required, and even a stable page is not released before the minimum render delay has elapsed.
 */
internal class PagePollTracker(
    private val stablePollsRequired: Int,
    private val minimumWaitMs: Long,
    private val blockedMarker: String,
) {
    private var lastSnapshot: String? = null
    private var hasSnapshot = false
    private var stablePolls = 0

    init {
        require(stablePollsRequired > 0) { "stablePollsRequired must be positive" }
        require(minimumWaitMs >= 0L) { "minimumWaitMs must not be negative" }
        require(blockedMarker.isNotBlank()) { "blockedMarker must not be blank" }
    }

    fun onSnapshot(
        source: String?,
        elapsedMs: Long,
    ): PagePollDecision {
        if (source == null) return PagePollDecision.Continue

        val decision =
            if (source.contains(blockedMarker, ignoreCase = true)) {
                PagePollDecision.Release(source)
            } else {
                stablePolls =
                    if (hasSnapshot && source == lastSnapshot) {
                        stablePolls + 1
                    } else {
                        0
                    }
                lastSnapshot = source
                hasSnapshot = true

                if (stablePolls >= stablePollsRequired && elapsedMs >= minimumWaitMs) {
                    PagePollDecision.Release(source)
                } else {
                    PagePollDecision.Continue
                }
            }
        return decision
    }
}

/**
 * Ensures every completion path, including coroutine cancellation, performs WebView cleanup
 * at most once. The caller supplies the dispatcher so this guard remains JVM-testable.
 */
internal class ReleaseOnce(
    private val onRelease: (String?) -> Unit,
) {
    private val released = AtomicBoolean(false)

    val isReleased: Boolean get() = released.get()

    fun release(source: String?) {
        if (released.compareAndSet(false, true)) onRelease(source)
    }
}
