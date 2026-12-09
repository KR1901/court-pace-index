package ink.courtpace.index.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ink.courtpace.index.core.h2h.H2HAnalytics
import ink.courtpace.index.core.h2h.H2HMatch
import ink.courtpace.index.core.h2h.H2HPlayerProfile
import ink.courtpace.index.ui.glass.GlassSurface
import ink.courtpace.index.ui.glass.HairLine
import ink.courtpace.index.ui.glass.SectionLabel
import ink.courtpace.index.ui.theme.PaceTheme

@Composable
internal fun H2HScoreCard(
    first: H2HPlayerProfile,
    second: H2HPlayerProfile,
    meetings: List<H2HMatch>,
) {
    val colors = PaceTheme.colors
    val firstWins = H2HAnalytics.winsAgainst(first.player.id, meetings)
    val secondWins = H2HAnalytics.winsAgainst(second.player.id, meetings)
    val firstSets = H2HAnalytics.setRecord(first.player.id, meetings)
    val secondSets = H2HAnalytics.setRecord(second.player.id, meetings)
    GlassSurface(
        modifier = Modifier.fillMaxWidth(),
        contentPadding = PaddingValues(18.dp),
        elevation = 16.dp,
    ) {
        SectionLabel("HEAD-TO-HEAD MATCH WINS")
        Spacer(Modifier.height(10.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = first.player.name,
                    style = TextStyle(fontSize = 13.sp, fontWeight = FontWeight.SemiBold),
                    color = colors.text,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )
                Text(
                    text = firstWins.toString(),
                    style = TextStyle(fontSize = 34.sp, fontWeight = FontWeight.Bold),
                    color = colors.accent,
                )
            }
            Text(
                text = "–",
                style = TextStyle(fontSize = 24.sp, fontWeight = FontWeight.Light),
                color = colors.textFaint,
                modifier = Modifier.padding(horizontal = 12.dp),
            )
            Column(
                modifier = Modifier.weight(1f),
                horizontalAlignment = Alignment.End,
            ) {
                Text(
                    text = second.player.name,
                    style = TextStyle(fontSize = 13.sp, fontWeight = FontWeight.SemiBold),
                    color = colors.text,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )
                Text(
                    text = secondWins.toString(),
                    style = TextStyle(fontSize = 34.sp, fontWeight = FontWeight.Bold),
                    color = colors.accent,
                )
            }
        }
        HairLine(Modifier.padding(vertical = 10.dp))
        SectionLabel("SET & TIEBREAK RECORD")
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            H2HSetSummary(
                modifier = Modifier.weight(1f),
                record = firstSets,
                alignEnd = false,
            )
            H2HSetSummary(
                modifier = Modifier.weight(1f),
                record = secondSets,
                alignEnd = true,
            )
        }
        Text(
            text =
                "Score recorded for ${firstSets.matchesWithScores}/${meetings.size} meetings · " +
                    "completed sets in ${firstSets.matchesWithCompletedSets}",
            style = TextStyle(fontSize = 11.sp),
            color = colors.textDim,
        )
    }
}
