package ink.courtpace.index.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ink.courtpace.index.core.playerstats.HeightGroupSummary
import ink.courtpace.index.ui.glass.GlassSurface
import ink.courtpace.index.ui.glass.HairLine
import ink.courtpace.index.ui.theme.PaceTheme

@Composable
internal fun HeightGroupCard(
    group: HeightGroupSummary,
    rank: Int,
    cohortLabel: String,
) {
    val colors = PaceTheme.colors
    GlassSurface(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(22.dp),
        contentPadding = PaddingValues(15.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(
                modifier = Modifier.size(30.dp).clip(CircleShape).background(colors.accentSoft),
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    text = rank.toString(),
                    style = TextStyle(fontSize = 13.sp, fontWeight = FontWeight.Bold),
                    color = colors.text,
                )
            }
            Spacer(Modifier.width(10.dp))
            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text(
                    text = group.label,
                    style = TextStyle(fontSize = 14.sp, fontWeight = FontWeight.SemiBold),
                    color = colors.text,
                )
                Text(
                    text =
                        group.players.toString() + " " + cohortLabel + " · " +
                            group.playersWithSeasonData + " with results · " +
                            group.playersWithValidStats + " with valid game stats",
                    style = TextStyle(fontSize = 10.5.sp),
                    color = colors.textDim,
                )
            }
        }
        HairLine()
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            GroupMetric(label = "Hold", value = formatPct(group.holdPct), modifier = Modifier.weight(1f))
            GroupMetric(label = "Break", value = formatPct(group.breakPct), modifier = Modifier.weight(1f))
            GroupMetric(label = "H+B", value = group.combined?.let { formatNumber(it) } ?: "—", modifier = Modifier.weight(1f))
        }
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Text(
                text = "W–L " + group.wins + "–" + group.losses + " · " + (group.winPct?.let { formatPct(it) } ?: "—") + " wins",
                style = TextStyle(fontSize = 11.sp),
                color = colors.textDim,
            )
            Text(
                text = group.matches.toString() + " matches",
                style = TextStyle(fontSize = 11.sp),
                color = colors.textFaint,
            )
        }
        Text(
            text =
                "Service games held " + group.serviceGamesWon + "/" + group.serviceGames + " · Return games won " + group.returnGamesWon +
                    "/" +
                    group.returnGames,
            style = TextStyle(fontSize = 10.sp),
            color = colors.textFaint,
        )
    }
}
