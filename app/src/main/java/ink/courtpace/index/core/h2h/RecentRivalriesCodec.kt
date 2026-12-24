package ink.courtpace.index.core.h2h

import java.nio.charset.StandardCharsets
import java.util.Base64

/**
 * Versioned SharedPreferences codec for recent H2H pairs.
 *
 * Base64-url encoding each field prevents player names or country labels containing separators
 * or newlines from corrupting another saved pair. The decoder also accepts the original v1
 * delimiter format so existing installations keep their saved rivalries after upgrading.
 */
internal object RecentRivalriesCodec {
    private const val VERSION_HEADER = "v2\n"
    private const val MAX_RECENT_RIVALRIES = 5
    private const val FIELD_COUNT = 6
    private const val FIRST_ID_INDEX = 0
    private const val FIRST_NAME_INDEX = 1
    private const val FIRST_COUNTRY_INDEX = 2
    private const val SECOND_ID_INDEX = 3
    private const val SECOND_NAME_INDEX = 4
    private const val SECOND_COUNTRY_INDEX = 5

    fun encode(
        pairs: List<Pair<H2HPlayer, H2HPlayer>>,
    ): String =
        VERSION_HEADER +
            pairs
                .take(MAX_RECENT_RIVALRIES)
                .joinToString("\n") { (first, second) ->
                    listOf(
                        first.id,
                        first.name,
                        first.country.orEmpty(),
                        second.id,
                        second.name,
                        second.country.orEmpty(),
                    ).joinToString("|", transform = ::encodeField)
                }

    fun decode(
        raw: String,
        limit: Int = MAX_RECENT_RIVALRIES,
    ): List<Pair<H2HPlayer, H2HPlayer>> {
        if (raw.isBlank() || limit <= 0) return emptyList()
        return if (raw.startsWith(VERSION_HEADER)) {
            decodeV2(raw.removePrefix(VERSION_HEADER), limit)
        } else {
            decodeV1(raw, limit)
        }
    }

    private fun decodeV2(
        raw: String,
        limit: Int,
    ): List<Pair<H2HPlayer, H2HPlayer>> =
        raw
            .lineSequence()
            .mapNotNull { line ->
                val parts = line.split("|")
                if (parts.size != FIELD_COUNT) return@mapNotNull null
                runCatching {
                    H2HPlayer(
                        decodeField(parts[FIRST_ID_INDEX]),
                        decodeField(parts[FIRST_NAME_INDEX]),
                        decodeField(parts[FIRST_COUNTRY_INDEX]).ifBlank { null },
                    ) to
                        H2HPlayer(
                            decodeField(parts[SECOND_ID_INDEX]),
                            decodeField(parts[SECOND_NAME_INDEX]),
                            decodeField(parts[SECOND_COUNTRY_INDEX]).ifBlank { null },
                        )
                }.getOrNull()
            }.take(limit)
            .toList()

    private fun decodeV1(
        raw: String,
        limit: Int,
    ): List<Pair<H2HPlayer, H2HPlayer>> =
        raw
            .lineSequence()
            .mapNotNull { line ->
                val parts = line.split("|")
                if (parts.size != FIELD_COUNT) return@mapNotNull null
                H2HPlayer(
                    parts[FIRST_ID_INDEX],
                    parts[FIRST_NAME_INDEX],
                    parts[FIRST_COUNTRY_INDEX].ifBlank { null },
                ) to
                    H2HPlayer(
                        parts[SECOND_ID_INDEX],
                        parts[SECOND_NAME_INDEX],
                        parts[SECOND_COUNTRY_INDEX].ifBlank { null },
                    )
            }.take(limit)
            .toList()

    private fun encodeField(value: String): String =
        Base64
            .getUrlEncoder()
            .withoutPadding()
            .encodeToString(value.toByteArray(StandardCharsets.UTF_8))

    private fun decodeField(value: String): String =
        String(Base64.getUrlDecoder().decode(value), StandardCharsets.UTF_8)
}
