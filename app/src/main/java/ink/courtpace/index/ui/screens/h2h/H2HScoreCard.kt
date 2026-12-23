package ink.courtpace.index.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.Role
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
import java.util.Locale

private data class SurfaceSplitItem(
    val filter: H2HMeetingFilter,
    val label: String,
    val firstWins: Int,
    val secondWins: Int,
)

@Composable
internal fun H2HScoreCard(
    first: H2HPlayerProfile,
    second: H2HPlayerProfile,
    meetings: List<H2HMatch>,
    onSurfaceClick: (H2HMeetingFilter) -> Unit,
) {
    val colors = PaceTheme.colors
    val tokens = h2hTokens(colors)
    val firstWins = remember(first.player.id, meetings) { H2HAnalytics.winsAgainst(first.player.id, meetings) }
    val secondWins = remember(second.player.id, meetings) { H2HAnalytics.winsAgainst(second.player.id, meetings) }
    val firstSets = remember(first.player.id, meetings) { H2HAnalytics.setRecord(first.player.id, meetings) }
    val secondSets = remember(second.player.id, meetings) { H2HAnalytics.setRecord(second.player.id, meetings) }
    val surfaceSplits =
        remember(first.player.id, second.player.id, meetings) {
            listOf(
                H2HMeetingFilter.HARD to "Hard",
                H2HMeetingFilter.CLAY to "Clay",
                H2HMeetingFilter.GRASS to "Grass",
            ).map { (filter, label) ->
                val filtered = meetings.filter(filter::matches)
                SurfaceSplitItem(
                    filter = filter,
                    label = label,
                    firstWins = H2HAnalytics.winsAgainst(first.player.id, filtered),
                    secondWins = H2HAnalytics.winsAgainst(second.player.id, filtered),
                )
            }
        }

    GlassSurface(
        modifier = Modifier.fillMaxWidth(),
        contentPadding = PaddingValues(18.dp),
        elevation = 16.dp,
    ) {
        SectionLabel("HEAD-TO-HEAD MATCH WINS")
        Spacer(Modifier.height(10.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.Bottom,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                PlayerNameWithIoc(
                    name = first.player.name,
                    ioc = first.player.country,
                    alignEnd = false,
                )
                Text(
                    text = firstWins.toString(),
                    style =
                        TextStyle(
                            fontSize = 38.sp,
                            fontWeight = FontWeight.ExtraBold,
                            letterSpacing = (-1.4).sp,
                            fontFeatureSettings = "tnum",
                        ),
                    color = tokens.p1Text,
                )
            }
            Text(
                text = "–",
                style = TextStyle(fontSize = 24.sp, fontWeight = FontWeight.Light),
                color = colors.textFaint,
                modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
            )
            Column(
                modifier = Modifier.weight(1f),
                horizontalAlignment = Alignment.End,
                verticalArrangement = Arrangement.spacedBy(2.dp),
            ) {
                PlayerNameWithIoc(
                    name = second.player.name,
                    ioc = second.player.country,
                    alignEnd = true,
                )
                Text(
                    text = secondWins.toString(),
                    style =
                        TextStyle(
                            fontSize = 38.sp,
                            fontWeight = FontWeight.ExtraBold,
                            letterSpacing = (-1.4).sp,
                            fontFeatureSettings = "tnum",
                        ),
                    color = tokens.p2Text,
                )
            }
        }

        Spacer(Modifier.height(10.dp))
        SplitRatioBar(
            firstValue = firstWins.toDouble(),
            secondValue = secondWins.toDouble(),
            height = 8.dp,
        )

        Spacer(Modifier.height(12.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            surfaceSplits.forEach { split ->
                val tint =
                    when (split.filter) {
                        H2HMeetingFilter.HARD -> tokens.hardTint
                        H2HMeetingFilter.CLAY -> tokens.clayTint
                        H2HMeetingFilter.GRASS -> tokens.grassTint
                        else -> colors.textDim
                    }
                SurfaceMiniTile(
                    modifier = Modifier.weight(1f),
                    label = split.label,
                    firstWins = split.firstWins,
                    secondWins = split.secondWins,
                    tint = tint,
                    onClick = { onSurfaceClick(split.filter) },
                )
            }
        }

        HairLine(Modifier.padding(vertical = 12.dp))
        SectionLabel("SET & TIEBREAK RECORD")
        Spacer(Modifier.height(8.dp))
        H2HSetSummary(
            first = firstSets,
            second = secondSets,
        )
        Spacer(Modifier.height(10.dp))
        Text(
            text =
                "Score recorded for ${firstSets.matchesWithScores}/${meetings.size} meetings · " +
                    "completed sets in ${firstSets.matchesWithCompletedSets}",
            style = TextStyle(fontSize = 10.5.sp, fontFeatureSettings = "tnum"),
            color = colors.textFaint,
        )
    }
}

@Composable
private fun PlayerNameWithIoc(
    name: String,
    ioc: String?,
    alignEnd: Boolean,
) {
    val colors = PaceTheme.colors
    val tokens = h2hTokens(colors)
    Row(
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(5.dp),
    ) {
        if (alignEnd && !ioc.isNullOrBlank()) {
            IocPill(ioc = ioc, bg = tokens.trackBg, textColor = colors.textDim)
        }
        Text(
            text = name,
            style = TextStyle(fontSize = 12.5.sp, fontWeight = FontWeight.Bold),
            color = colors.text,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
        if (!alignEnd && !ioc.isNullOrBlank()) {
            IocPill(ioc = ioc, bg = tokens.trackBg, textColor = colors.textDim)
        }
    }
}

@Composable
private fun IocPill(
    ioc: String,
    bg: Color,
    textColor: Color,
) {
    Text(
        text = ioc.uppercase(Locale.ROOT),
        style = TextStyle(fontSize = 9.5.sp, fontWeight = FontWeight.Bold, letterSpacing = 0.4.sp),
        color = textColor,
        modifier =
            Modifier
                .clip(RoundedCornerShape(6.dp))
                .background(bg)
                .padding(horizontal = 5.dp, vertical = 2.dp),
    )
}

@Composable
private fun SurfaceMiniTile(
    modifier: Modifier,
    label: String,
    firstWins: Int,
    secondWins: Int,
    tint: Color,
    onClick: () -> Unit,
) {
    val colors = PaceTheme.colors
    val tokens = h2hTokens(colors)
    val shape = RoundedCornerShape(12.dp)
    Column(
        modifier =
            modifier
                .clip(shape)
                .background(tokens.chipBg, shape)
                .border(1.dp, tokens.chipBorder, shape)
                .clickable(role = Role.Button, onClick = onClick)
                .padding(horizontal = 8.dp, vertical = 7.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(3.dp),
    ) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            Box(Modifier.size(5.dp).background(tint, CircleShape))
            Text(
                text = label.uppercase(Locale.ROOT),
                style = TextStyle(fontSize = 9.5.sp, fontWeight = FontWeight.Bold, letterSpacing = 0.4.sp),
                color = tint,
            )
        }
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(3.dp),
        ) {
            Text(
                text = firstWins.toString(),
                style = TextStyle(fontSize = 13.sp, fontWeight = FontWeight.Bold, fontFeatureSettings = "tnum"),
                color = if (firstWins > secondWins) tokens.p1Text else colors.text,
            )
            Text(
                text = "–",
                style = TextStyle(fontSize = 12.sp),
                color = colors.textFaint,
            )
            Text(
                text = secondWins.toString(),
                style = TextStyle(fontSize = 13.sp, fontWeight = FontWeight.Bold, fontFeatureSettings = "tnum"),
                color = if (secondWins > firstWins) tokens.p2Text else colors.text,
            )
        }
    }
}
