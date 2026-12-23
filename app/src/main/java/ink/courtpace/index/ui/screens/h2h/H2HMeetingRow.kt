package ink.courtpace.index.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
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
import ink.courtpace.index.ui.glass.GlassSurface
import ink.courtpace.index.ui.theme.PaceTheme
import java.util.Locale

@Suppress("CyclomaticComplexMethod")
@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun H2HMeetingRow(
    match: H2HMatch,
    firstPlayerId: String,
    onClick: (() -> Unit)? = null,
) {
    val colors = PaceTheme.colors
    val tokens = h2hTokens(colors)
    val firstWon = match.winnerId == firstPlayerId
    val winnerTextColor = if (firstWon) tokens.p1Text else tokens.p2Text
    val winnerBarColor = if (firstWon) tokens.p1Bar else tokens.p2Bar

    val rowModifier =
        if (onClick != null) {
            Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(18.dp))
                .clickable(role = Role.Button, onClickLabel = "Open ${match.eventName} pace details") { onClick() }
        } else {
            Modifier.fillMaxWidth()
        }
    GlassSurface(
        modifier = rowModifier,
        shape = RoundedCornerShape(18.dp),
        contentPadding = PaddingValues(0.dp),
        elevation = 6.dp,
    ) {
        Row(
            modifier =
                Modifier
                    .fillMaxWidth()
                    .height(IntrinsicSize.Min),
        ) {
            Box(
                modifier =
                    Modifier
                        .width(4.dp)
                        .fillMaxHeight()
                        .background(winnerBarColor),
            )
            Column(
                modifier =
                    Modifier
                        .weight(1f)
                        .padding(horizontal = 13.dp, vertical = 11.dp),
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.Top,
                ) {
                    Text(
                        text = match.eventName,
                        style = TextStyle(fontSize = 12.5.sp, fontWeight = FontWeight.Bold),
                        color = colors.text,
                        modifier = Modifier.weight(1f),
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis,
                    )
                    Spacer(Modifier.width(8.dp))
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        Text(
                            text = H2HAnalytics.formatDate(match.date),
                            style =
                                TextStyle(
                                    fontSize = 10.5.sp,
                                    fontWeight = FontWeight.SemiBold,
                                    fontFeatureSettings = "tnum",
                                ),
                            color = colors.textFaint,
                        )
                        if (onClick != null) {
                            Text(
                                text = "Pace ›",
                                style = TextStyle(fontSize = 10.sp, fontWeight = FontWeight.SemiBold),
                                color = winnerTextColor,
                            )
                        }
                    }
                }

                Spacer(Modifier.height(5.dp))
                Text(
                    text = "${match.winnerName} def. ${match.loserName}",
                    style = TextStyle(fontSize = 11.5.sp, fontWeight = FontWeight.SemiBold),
                    color = winnerTextColor,
                )
                Spacer(Modifier.height(2.dp))
                Text(
                    text = match.score?.trim()?.takeIf { it.isNotEmpty() } ?: "Score not supplied by source",
                    style =
                        TextStyle(
                            fontSize = 11.5.sp,
                            fontWeight = FontWeight.Medium,
                            fontFeatureSettings = "tnum",
                        ),
                    color = colors.textDim,
                )

                val surfaceLabel = match.surface?.trim()?.takeIf { it.isNotEmpty() }
                val roundLabel = match.round?.trim()?.takeIf { it.isNotEmpty() }
                val isSlam = match.level?.equals("G", ignoreCase = true) == true
                if (surfaceLabel != null || roundLabel != null || isSlam) {
                    Spacer(Modifier.height(7.dp))
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(5.dp),
                        verticalArrangement = Arrangement.spacedBy(5.dp),
                    ) {
                        if (surfaceLabel != null) {
                            val (fg, bg) = surfaceBadgeColors(surfaceLabel, tokens, colors.textDim)
                            MeetingPill(
                                text = surfaceLabel.replaceFirstChar { it.titlecase(Locale.ROOT) },
                                textColor = fg,
                                bgColor = bg,
                                showDot = true,
                            )
                        }
                        if (roundLabel != null) {
                            val isFinal =
                                roundLabel.equals("F", ignoreCase = true) ||
                                    roundLabel.equals("FINAL", ignoreCase = true)
                            MeetingPill(
                                text = if (isFinal) "Final" else roundLabel,
                                textColor = if (isFinal) tokens.finalTint else colors.textDim,
                                bgColor = if (isFinal) tokens.finalSoft else tokens.trackBg,
                                showDot = false,
                            )
                        }
                        if (isSlam) {
                            MeetingPill(
                                text = "Grand Slam",
                                textColor = tokens.slamTint,
                                bgColor = tokens.slamSoft,
                                showDot = false,
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun MeetingPill(
    text: String,
    textColor: Color,
    bgColor: Color,
    showDot: Boolean,
) {
    Row(
        modifier =
            Modifier
                .clip(CircleShape)
                .background(bgColor, CircleShape)
                .padding(horizontal = 8.dp, vertical = 3.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        if (showDot) {
            Box(Modifier.size(5.dp).background(textColor, CircleShape))
        }
        Text(
            text = text,
            style = TextStyle(fontSize = 9.5.sp, fontWeight = FontWeight.Bold, letterSpacing = 0.2.sp),
            color = textColor,
        )
    }
}

private fun surfaceBadgeColors(
    surface: String,
    tokens: H2HVisualTokens,
    fallbackText: Color,
): Pair<Color, Color> =
    when (surface.lowercase(Locale.ROOT)) {
        "hard" -> tokens.hardTint to tokens.hardSoft
        "clay" -> tokens.clayTint to tokens.claySoft
        "grass" -> tokens.grassTint to tokens.grassSoft
        else -> fallbackText to tokens.trackBg
    }
