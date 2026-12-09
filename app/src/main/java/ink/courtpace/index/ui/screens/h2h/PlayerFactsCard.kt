package ink.courtpace.index.ui.screens

import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.height
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ink.courtpace.index.core.h2h.H2HAnalytics
import ink.courtpace.index.core.h2h.H2HPlayerProfile
import ink.courtpace.index.ui.glass.GlassSurface
import ink.courtpace.index.ui.theme.PaceTheme

@Composable
internal fun PlayerFactsCard(
    modifier: Modifier,
    profile: H2HPlayerProfile,
) {
    val colors = PaceTheme.colors
    val age = H2HAnalytics.age(profile.birthDate)
    GlassSurface(
        modifier = modifier,
        contentPadding = PaddingValues(12.dp),
        elevation = 8.dp,
    ) {
        Text(
            text = profile.player.name,
            style = TextStyle(fontSize = 12.sp, fontWeight = FontWeight.SemiBold),
            color = colors.text,
            maxLines = 2,
            minLines = 2,
            overflow = TextOverflow.Ellipsis,
        )
        Spacer(Modifier.height(8.dp))
        FactLine(
            "Current rank",
            profile.currentRank?.let { "#$it" } ?: if (profile.rankingAvailable) "Unranked" else "Unavailable",
        )
        FactLine("Age", age?.let { "$it years" } ?: "Unavailable")
        FactLine("Height", H2HAnalytics.formatHeight(profile.heightCm))
        profile.rankingDate?.let {
            Text(
                text = "Rank as of ${H2HAnalytics.formatDate(it)}",
                style = TextStyle(fontSize = 9.5.sp),
                color = colors.textFaint,
            )
        }
    }
}
