package ink.courtpace.index.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ink.courtpace.index.core.h2h.H2HRecord
import ink.courtpace.index.ui.theme.PaceTheme
import java.util.Locale

@Composable
internal fun RecordPlayerColumn(
    modifier: Modifier,
    name: String,
    record: H2HRecord,
    setRecord: ink.courtpace.index.core.h2h.H2HSetRecord,
) {
    val colors = PaceTheme.colors
    val winPercentage =
        record.winPercentage?.let {
            String.format(Locale.ROOT, "%.1f%%", it)
        } ?: "—"
    Column(modifier = modifier, verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(
            text = name,
            style = TextStyle(fontSize = 11.5.sp, fontWeight = FontWeight.SemiBold),
            color = colors.text,
            maxLines = 2,
            minLines = 2,
            overflow = TextOverflow.Ellipsis,
        )
        Text(
            text = if (record.wins == null || record.losses == null) "—" else "${record.wins}–${record.losses}",
            style = TextStyle(fontSize = 23.sp, fontWeight = FontWeight.Bold),
            color = colors.accent,
        )
        Text(
            text = "Win% $winPercentage",
            style = TextStyle(fontSize = 11.sp, fontWeight = FontWeight.Medium),
            color = colors.textDim,
        )
        Text(
            text = "${record.titles} titles",
            style = TextStyle(fontSize = 11.sp, fontWeight = FontWeight.Medium),
            color = colors.textDim,
        )
        val setWl =
            if (setRecord.setsWon == null || setRecord.setsLost == null) {
                "—"
            } else {
                "${setRecord.setsWon}–${setRecord.setsLost}"
            }
        val setWinPct =
            setRecord.winPercentage?.let {
                String.format(Locale.ROOT, "%.1f%%", it)
            } ?: "—"
        val tbWl =
            if (setRecord.tiebreaksWon == null || setRecord.tiebreaksLost == null) {
                "—"
            } else {
                "${setRecord.tiebreaksWon}–${setRecord.tiebreaksLost}"
            }
        Text(
            text = "Set W/L $setWl",
            style = TextStyle(fontSize = 11.sp, fontWeight = FontWeight.Medium),
            color = colors.textDim,
        )
        Text(
            text = "Set Win% $setWinPct",
            style = TextStyle(fontSize = 11.sp, fontWeight = FontWeight.Medium),
            color = colors.textDim,
        )
        Text(
            text = "Tiebreak W/L $tbWl",
            style = TextStyle(fontSize = 11.sp, fontWeight = FontWeight.Medium),
            color = colors.textDim,
        )
        val tiebreakWinPct =
            setRecord.tiebreakWinPercentage?.let {
                String.format(Locale.ROOT, "%.1f%%", it)
            } ?: "—"
        Text(
            text = "Tiebreak Win% $tiebreakWinPct",
            style = TextStyle(fontSize = 11.sp, fontWeight = FontWeight.Medium),
            color = colors.textDim,
        )
    }
}
