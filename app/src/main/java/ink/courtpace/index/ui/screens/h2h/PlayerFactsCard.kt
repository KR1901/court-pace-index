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
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ink.courtpace.index.core.h2h.H2HAnalytics
import ink.courtpace.index.core.h2h.H2HPlayerProfile
import ink.courtpace.index.ui.glass.GlassSurface
import ink.courtpace.index.ui.glass.SectionLabel
import ink.courtpace.index.ui.theme.PaceTheme
import java.util.Locale

@Composable
internal fun PlayerProfileCard(
    first: H2HPlayerProfile,
    second: H2HPlayerProfile,
    modifier: Modifier = Modifier,
) {
    val colors = PaceTheme.colors
    val firstAge = H2HAnalytics.age(first.birthDate)?.let { "$it yrs" } ?: "Unavailable"
    val secondAge = H2HAnalytics.age(second.birthDate)?.let { "$it yrs" } ?: "Unavailable"

    GlassSurface(
        modifier = modifier.fillMaxWidth(),
        contentPadding = PaddingValues(16.dp),
        elevation = 10.dp,
    ) {
        SectionLabel("PLAYER PROFILE")
        Spacer(Modifier.height(10.dp))
        Column(verticalArrangement = Arrangement.spacedBy(9.dp)) {
            ProfileComparisonRow(
                label = "RANK · HIGH",
                left = formatRankWithBest(first, colors.textDim),
                right = formatRankWithBest(second, colors.textDim),
            )
            ProfileComparisonRow(
                label = "RANK DATE",
                left =
                    buildAnnotatedString {
                        append(first.rankingDate?.let { H2HAnalytics.formatDate(it) } ?: "—")
                    },
                right =
                    buildAnnotatedString {
                        append(second.rankingDate?.let { H2HAnalytics.formatDate(it) } ?: "—")
                    },
            )
            ProfileComparisonRow(
                label = "AGE",
                left = buildAnnotatedString { append(firstAge) },
                right = buildAnnotatedString { append(secondAge) },
            )
            ProfileComparisonRow(
                label = "HEIGHT",
                left = buildAnnotatedString { append(H2HAnalytics.formatHeight(first.heightCm)) },
                right = buildAnnotatedString { append(H2HAnalytics.formatHeight(second.heightCm)) },
            )
        }
    }
}

@Composable
private fun ProfileComparisonRow(
    label: String,
    left: androidx.compose.ui.text.AnnotatedString,
    right: androidx.compose.ui.text.AnnotatedString,
) {
    val colors = PaceTheme.colors
    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Text(
            text = left,
            modifier = Modifier.weight(1f),
            style =
                TextStyle(
                    fontSize = 12.sp,
                    fontWeight = FontWeight.SemiBold,
                    fontFeatureSettings = "tnum",
                ),
            color = colors.text,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
        Text(
            text = label.uppercase(Locale.ROOT),
            style =
                TextStyle(
                    fontSize = 9.5.sp,
                    fontWeight = FontWeight.SemiBold,
                    letterSpacing = 0.6.sp,
                ),
            color = colors.textFaint,
            textAlign = TextAlign.Center,
        )
        Text(
            text = right,
            modifier = Modifier.weight(1f),
            style =
                TextStyle(
                    fontSize = 12.sp,
                    fontWeight = FontWeight.SemiBold,
                    fontFeatureSettings = "tnum",
                ),
            color = colors.text,
            textAlign = TextAlign.End,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

private fun formatRankWithBest(
    profile: H2HPlayerProfile,
    dimColor: androidx.compose.ui.graphics.Color,
) = buildAnnotatedString {
    val primary =
        profile.currentRank?.let { "#$it" }
            ?: if (profile.rankingAvailable) "Unranked" else "Unavailable"
    append(primary)
    profile.bestRank?.let { best ->
        withStyle(SpanStyle(color = dimColor, fontWeight = FontWeight.Medium, fontSize = 10.5.sp)) {
            append(" (#$best)")
        }
    }
}
