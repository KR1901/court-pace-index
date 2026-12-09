package ink.courtpace.index.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ink.courtpace.index.core.playerstats.PlayerRankingMetric
import ink.courtpace.index.core.playerstats.PlayerRankingRow
import ink.courtpace.index.core.playerstats.PlayerStatsAnalytics
import ink.courtpace.index.ui.glass.HairLine
import ink.courtpace.index.ui.theme.PaceTheme

@Composable
internal fun PlayerRankingItem(
    row: PlayerRankingRow,
    metric: PlayerRankingMetric,
) {
    val colors = PaceTheme.colors
    Column(
        modifier = Modifier.fillMaxWidth().padding(vertical = 3.dp),
        verticalArrangement = Arrangement.spacedBy(5.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                text = row.rank?.let { "#" + it } ?: "—",
                modifier = Modifier.width(42.dp),
                style = TextStyle(fontSize = 18.sp, fontWeight = FontWeight.Bold),
                color = if (row.qualified) colors.accent else colors.textFaint,
            )
            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text(
                    text = row.player.name,
                    style = TextStyle(fontSize = 14.sp, fontWeight = FontWeight.SemiBold),
                    color = colors.text,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                val height = PlayerStatsAnalytics.heightText(row.player.heightCm)
                val top100 = row.player.currentRank?.let { " · Current #" + it } ?: ""
                Text(
                    text = (row.player.country ?: "—") + " · " + height + top100,
                    style = TextStyle(fontSize = 10.5.sp),
                    color = colors.textDim,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            Column(horizontalAlignment = Alignment.End, verticalArrangement = Arrangement.spacedBy(1.dp)) {
                Text(
                    text = row.score?.let { formatMetric(it, metric) } ?: "—",
                    style = TextStyle(fontSize = 18.sp, fontWeight = FontWeight.Bold),
                    color = colors.text,
                )
                Text(
                    text = if (row.qualified) metric.label else "Low sample",
                    style = TextStyle(fontSize = 9.5.sp),
                    color = colors.textFaint,
                )
            }
        }
        if (row.holdPct != null || row.breakPct != null) {
            Text(
                text =
                    "Hold " + formatPct(row.holdPct) + "  ·  Break " + formatPct(row.breakPct) + "  ·  H+B " +
                        (row.combined?.let { formatNumber(it) } ?: "—"),
                style = TextStyle(fontSize = 11.5.sp, fontWeight = FontWeight.Medium),
                color = colors.textDim,
            )
        } else {
            Text("No service/return statistics for this year and surface", color = colors.textFaint, fontSize = 11.sp)
        }
        Text(
            text =
                "S " + row.serviceGames + " games  ·  R " + row.returnGames + " games  ·  " + row.wins + "–" + row.losses + " W–L  ·  " +
                    row.matches +
                    " matches",
            style = TextStyle(fontSize = 10.sp),
            color = colors.textFaint,
        )
        HairLine()
    }
}
