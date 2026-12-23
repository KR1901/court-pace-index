package ink.courtpace.index.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import ink.courtpace.index.core.h2h.H2HSetRecord
import java.util.Locale

@Composable
internal fun H2HSetSummary(
    first: H2HSetRecord,
    second: H2HSetRecord,
    modifier: Modifier = Modifier,
) {
    Column(
        modifier = modifier,
        verticalArrangement = Arrangement.spacedBy(9.dp),
    ) {
        ComparisonStatRow(
            leftText = formatWonLost(first.setsWon, first.setsLost),
            label = "Set W/L",
            rightText = formatWonLost(second.setsWon, second.setsLost),
            leftValue = first.setsWon?.toDouble(),
            rightValue = second.setsWon?.toDouble(),
        )
        ComparisonStatRow(
            leftText = formatPercent(first.winPercentage),
            label = "Set Win %",
            rightText = formatPercent(second.winPercentage),
            leftValue = first.winPercentage,
            rightValue = second.winPercentage,
        )
        ComparisonStatRow(
            leftText = formatWonLost(first.tiebreaksWon, first.tiebreaksLost),
            label = "Tiebreak W/L",
            rightText = formatWonLost(second.tiebreaksWon, second.tiebreaksLost),
            leftValue = first.tiebreaksWon?.toDouble(),
            rightValue = second.tiebreaksWon?.toDouble(),
        )
        ComparisonStatRow(
            leftText = formatPercent(first.tiebreakWinPercentage),
            label = "Tiebreak Win %",
            rightText = formatPercent(second.tiebreakWinPercentage),
            leftValue = first.tiebreakWinPercentage,
            rightValue = second.tiebreakWinPercentage,
        )
    }
}

private fun formatWonLost(
    won: Int?,
    lost: Int?,
): String = if (won == null || lost == null) "—" else "$won–$lost"

private fun formatPercent(value: Double?): String = value?.let { String.format(Locale.ROOT, "%.1f%%", it) } ?: "—"
