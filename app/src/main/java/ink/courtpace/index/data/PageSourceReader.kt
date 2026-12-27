package ink.courtpace.index.data

/** Narrow seam for ATP page retrieval; tests can supply deterministic, offline page fixtures. */
internal fun interface PageSourceReader {
    suspend fun readPageSource(
        url: String,
        timeoutMs: Long = 45_000L,
    ): String?
}
