package ink.courtpace.index.core.h2h

import ink.courtpace.index.core.data.PaceData
import ink.courtpace.index.core.model.Tournament
import java.util.Locale

internal object TournamentMatcher {
    private const val MIN_SUBSTRING_MATCH_LENGTH = 4

    /**
     * Explicit aliases from historical ATP/TennisMyLife tournament titles to canonical
     * [PaceData] tournament IDs. Keys are normalized via [normalizeEventKey].
     */
    private val aliasToTournamentId: Map<String, String> =
        mapOf(
            "french" to "rolandgarros",
            "rolandgarros" to "rolandgarros",
            "australian" to "ausopen",
            "aus" to "ausopen",
            "us" to "usopen",
            "unitedstates" to "usopen",
            "wimbledon" to "wimbledon",
            "tourfinals" to "atpfinals",
            "finals" to "atpfinals",
            "nittofinals" to "atpfinals",
            "worldtourfinals" to "atpfinals",
            "nextgenfinals" to "nextgen",
            "nextgen" to "nextgen",
            "italian" to "rome",
            "internazionalibnlditalia" to "rome",
            "rome" to "rome",
            "canada" to "canada",
            "canadian" to "canada",
            "montreal" to "canada",
            "toronto" to "canada",
            "rogerscup" to "canada",
            "nationalbank" to "canada",
            "indianwells" to "indianwells",
            "bnpparibas" to "indianwells",
            "miami" to "miami",
            "montecarlo" to "montecarlo",
            "madrid" to "madrid",
            "mutuamadrid" to "madrid",
            "cincinnati" to "cincinnati",
            "westernsouthern" to "cincinnati",
            "shanghai" to "shanghai",
            "paris" to "paris",
            "rolexparis" to "paris",
            "hamburg" to "hamburg",
            "queensclub" to "queens",
            "queens" to "queens",
            "cinchchampionships" to "queens",
            "halle" to "halle",
            "terrawortmann" to "halle",
            "barcelona" to "barcelona",
            "bancsabadell" to "barcelona",
            "basel" to "basel",
            "swissindoors" to "basel",
            "vienna" to "vienna",
            "erstebank" to "vienna",
            "tokyo" to "tokyo",
            "japan" to "tokyo",
            "beijing" to "beijing",
            "china" to "beijing",
            "dubai" to "dubai",
            "doha" to "doha",
            "qatar" to "doha",
            "acapulco" to "acapulco",
            "mexican" to "acapulco",
            "rotterdam" to "rotterdam",
            "abnamro" to "rotterdam",
            "washington" to "washington",
            "citi" to "washington",
            "buenosaires" to "buenosaires",
            "argentina" to "buenosaires",
            "rio" to "rio",
            "santiago" to "santiago",
            "chile" to "santiago",
        )

    @Suppress("ReturnCount")
    fun resolveTournamentForMatch(
        data: PaceData,
        match: H2HMatch,
    ): Pair<Tournament, Int>? {
        val normalizedEvent = normalizeEventKey(match.eventName)
        if (normalizedEvent.isEmpty()) return null

        val aliasId = aliasToTournamentId[normalizedEvent]
        val matched =
            if (aliasId != null) {
                data.tournaments.firstOrNull { it.id == aliasId }
            } else {
                val exactMatches =
                    data.tournaments.filter { tournament ->
                        normalizeEventKey(tournament.name) == normalizedEvent ||
                            normalizeEventKey(tournament.id) == normalizedEvent
                    }
                val candidates =
                    when {
                        exactMatches.isNotEmpty() -> {
                            exactMatches
                        }

                        normalizedEvent.length < MIN_SUBSTRING_MATCH_LENGTH -> {
                            emptyList()
                        }

                        else -> {
                            data.tournaments.filter { tournament ->
                                val normalizedName = normalizeEventKey(tournament.name)
                                normalizedName.length >= MIN_SUBSTRING_MATCH_LENGTH &&
                                    (normalizedEvent.contains(normalizedName) || normalizedName.contains(normalizedEvent))
                            }
                        }
                    }
                candidates.singleOrNull()
            } ?: return null

        val targetYear = match.year ?: match.date?.year ?: data.latestSeason
        val resolvedSeason = data.detailSeason(matched.id, targetYear)
        return matched to resolvedSeason
    }

    internal fun normalizeEventKey(raw: String): String =
        raw
            .lowercase(Locale.US)
            .replace("masters 1000", "")
            .replace("masters", "")
            .replace("open", "")
            .replace("atp", "")
            .replace(Regex("[^a-z0-9]"), "")
}
