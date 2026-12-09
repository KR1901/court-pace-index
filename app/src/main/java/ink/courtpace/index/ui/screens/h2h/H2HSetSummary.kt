package ink.courtpace.index.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ink.courtpace.index.ui.theme.PaceTheme
import java.util.Locale

@Composable
internal fun H2HSetSummary(
    modifier: Modifier,
    record: ink.courtpace.index.core.h2h.H2HSetRecord,
    alignEnd: Boolean,
) {
    val colors = PaceTheme.colors
    val setRecord =
        if (record.setsWon == null || record.setsLost == null) {
            "—"
        } else {
            "${record.setsWon}–${record.setsLost}"
        }
    val winPercentage =
        record.winPercentage?.let {
            String.format(Locale.ROOT, "%.1f%%", it)
        } ?: "—"
    Column(
        modifier = modifier,
        horizontalAlignment = if (alignEnd) Alignment.End else Alignment.Start,
        verticalArrangement = Arrangement.spacedBy(3.dp),
    ) {
        Text(
            text = "SET W/L",
            style = TextStyle(fontSize = 9.5.sp, fontWeight = FontWeight.SemiBold, letterSpacing = 0.7.sp),
            color = colors.textFaint,
        )
        Text(
            text = setRecord,
            style = TextStyle(fontSize = 22.sp, fontWeight = FontWeight.Bold),
            color = colors.accent,
        )
        Text(
            text = "Set Win% $winPercentage",
            style = TextStyle(fontSize = 11.sp, fontWeight = FontWeight.Medium),
            color = colors.textDim,
        )
        val tiebreakRecord =
            if (record.tiebreaksWon == null || record.tiebreaksLost == null) {
                "—"
            } else {
                "${record.tiebreaksWon}–${record.tiebreaksLost}"
            }
        Text(
            text = "Tiebreak W/L $tiebreakRecord",
            style = TextStyle(fontSize = 11.sp, fontWeight = FontWeight.Medium),
            color = colors.textDim,
        )
        val tiebreakWinPercentage =
            record.tiebreakWinPercentage?.let {
                String.format(Locale.ROOT, "%.1f%%", it)
            } ?: "—"
        Text(
            text = "Tiebreak Win% $tiebreakWinPercentage",
            style = TextStyle(fontSize = 11.sp, fontWeight = FontWeight.Medium),
            color = colors.textDim,
        )
    }
}
