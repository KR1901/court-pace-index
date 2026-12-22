package ink.courtpace.index.ui.screens

import androidx.compose.runtime.Composable
import ink.courtpace.index.core.playerstats.HeightGroupSummary
import ink.courtpace.index.core.playerstats.PlayerRankingMetric

@Composable
internal fun HeightGroupRow(
    group: HeightGroupSummary,
    selected: PlayerRankingMetric?,
) {
    StatsRow(
        lead = null,
        title = group.label.substringBefore(" / "),
        subtitle = group.label.substringAfter(" / ") + " · " + group.players + " players",
        hold = group.holdPct,
        breakPct = group.breakPct,
        combined = group.combined,
        selected = selected,
        details =
            group.label + "\n" +
                group.players + " players · " + group.matches + " matches\n" +
                group.playersWithSeasonData + " with results · " + group.playersWithValidStats + " with valid game stats\n" +
                group.wins + "–" + group.losses + " W–L\n" +
                "Service games held " + group.serviceGamesWon + "/" + group.serviceGames + "\n" +
                "Return games won " + group.returnGamesWon + "/" + group.returnGames,
    )
}
