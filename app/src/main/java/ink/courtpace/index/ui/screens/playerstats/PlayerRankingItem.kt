package ink.courtpace.index.ui.screens

import androidx.compose.runtime.Composable
import ink.courtpace.index.core.playerstats.PlayerRankingMetric
import ink.courtpace.index.core.playerstats.PlayerRankingRow
import ink.courtpace.index.core.playerstats.PlayerStatsAnalytics

@Composable
internal fun PlayerRankingItem(
    row: PlayerRankingRow,
    metric: PlayerRankingMetric,
) {
    val lowSample = if (row.qualified) "" else " · low sample"
    val currentRank = row.player.currentRank?.let { "\nCurrent ranking #" + it } ?: ""
    StatsRow(
        lead = row.rank?.toString() ?: "—",
        title = row.player.name,
        subtitle = PlayerStatsAnalytics.heightText(row.player.heightCm) + lowSample,
        hold = row.holdPct,
        breakPct = row.breakPct,
        combined = row.combined,
        selected = metric,
        ioc = row.player.country,
        details =
            "Service games " + row.serviceGames + " · Return games " + row.returnGames + "\n" +
                row.wins + "–" + row.losses + " W–L · " + row.matches + " matches" + currentRank,
    )
}
