package ink.courtpace.index.ui.components

import android.content.Context
import android.content.Intent
import ink.courtpace.index.core.analytics.PaceAnalytics
import ink.courtpace.index.core.h2h.H2HAnalytics
import ink.courtpace.index.core.h2h.H2HComparison
import ink.courtpace.index.core.model.Metric
import ink.courtpace.index.core.model.Tournament

internal fun shareText(
    context: Context,
    subject: String,
    body: String,
) {
    val intent =
        Intent(Intent.ACTION_SEND).apply {
            type = "text/plain"
            putExtra(Intent.EXTRA_SUBJECT, subject)
            putExtra(Intent.EXTRA_TEXT, body)
        }
    context.startActivity(Intent.createChooser(intent, subject))
}

internal fun formatTournamentShareSummary(
    tournament: Tournament,
    season: Int,
    cpi: Double?,
    cpiSeason: Int?,
    speed: Double?,
    speedSource: String?,
): String =
    buildString {
        appendLine("${tournament.name} ($season)")
        appendLine("${tournament.level.label} · ${tournament.surfaceLabel} · ${tournament.location} · ${tournament.setting}")
        tournament.altitudeM?.let { appendLine("Altitude: $it m") }
        cpi?.let {
            val yearTag = cpiSeason?.let { y -> " ($y)" } ?: ""
            appendLine("CPI$yearTag: ${PaceAnalytics.format(it, Metric.CPI)} — ${PaceAnalytics.category(it).label}")
        }
        speed?.let {
            val src =
                when (speedSource) {
                    "live" -> "LIVE"
                    "computed" -> "CALC"
                    else -> "TA"
                }
            appendLine("Surface Speed ($season): ${PaceAnalytics.format(it, Metric.SPEED)} ($src) — ${PaceAnalytics.speedBand(it).label}")
        }
        append("Shared from Court Pace Index")
    }

internal fun formatH2HShareSummary(comparison: H2HComparison): String {
    val p1 = comparison.player1.player
    val p2 = comparison.player2.player
    val p1Wins = comparison.meetings.count { it.winnerId == p1.id }
    val p2Wins = comparison.meetings.count { it.winnerId == p2.id }
    val p1Sets = H2HAnalytics.setRecord(playerId = p1.id, meetings = comparison.meetings)
    val latest = comparison.meetings.firstOrNull()
    return buildString {
        appendLine("${p1.name} vs ${p2.name} — Head-to-Head")
        appendLine("Match record: $p1Wins–$p2Wins (${comparison.meetings.size} meetings)")
        if (p1Sets.setsPlayed > 0) {
            appendLine("Sets: ${p1Sets.setsWon}–${p1Sets.setsLost}")
        }
        if (p1Sets.tiebreaksPlayed > 0) {
            appendLine("Tiebreaks: ${p1Sets.tiebreaksWon}–${p1Sets.tiebreaksLost}")
        }
        latest?.let { match ->
            val date = H2HAnalytics.formatDate(match.date)
            val score = match.score?.trim().orEmpty()
            appendLine("Latest: ${match.eventName} ($date) — ${match.winnerName} def. ${match.loserName} $score".trim())
        }
        append("Shared from Court Pace Index")
    }
}
