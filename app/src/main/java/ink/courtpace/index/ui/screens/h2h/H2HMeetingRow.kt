package ink.courtpace.index.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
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
import ink.courtpace.index.ui.glass.GlassSurface
import ink.courtpace.index.ui.theme.PaceTheme

@Composable
internal fun H2HMeetingRow(
    match: H2HMatch,
    firstPlayerId: String,
) {
    val colors = PaceTheme.colors
    val firstWon = match.winnerId == firstPlayerId
    GlassSurface(
        modifier = Modifier.fillMaxWidth(),
        contentPadding = PaddingValues(horizontal = 13.dp, vertical = 11.dp),
        elevation = 6.dp,
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.Top,
        ) {
            Text(
                text = match.eventName,
                style = TextStyle(fontSize = 12.sp, fontWeight = FontWeight.SemiBold),
                color = colors.text,
                modifier = Modifier.weight(1f),
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
            Column(horizontalAlignment = Alignment.End) {
                Text(
                    text = "TOURNAMENT DATE",
                    style = TextStyle(fontSize = 8.sp, fontWeight = FontWeight.Medium, letterSpacing = 0.5.sp),
                    color = colors.textFaint,
                )
                Text(
                    text = H2HAnalytics.formatDate(match.date),
                    style = TextStyle(fontSize = 10.5.sp, fontWeight = FontWeight.Medium),
                    color = colors.textDim,
                )
            }
        }
        Spacer(Modifier.height(7.dp))
        Text(
            text = "${match.winnerName} def. ${match.loserName}",
            style = TextStyle(fontSize = 11.5.sp, fontWeight = FontWeight.Medium),
            color = if (firstWon) colors.accent else colors.text,
        )
        Text(
            text = match.score?.trim()?.takeIf { it.isNotEmpty() } ?: "Score not supplied by source",
            style = TextStyle(fontSize = 11.sp),
            color = colors.textDim,
        )
        val details =
            listOfNotNull(
                match.round?.takeIf { it.isNotBlank() },
                match.surface?.replaceFirstChar { it.uppercase() },
            ).joinToString(" · ")
        if (details.isNotBlank()) {
            Text(
                text = details,
                style = TextStyle(fontSize = 9.5.sp),
                color = colors.textFaint,
            )
        }
    }
}
