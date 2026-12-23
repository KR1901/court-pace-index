package ink.courtpace.index.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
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
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ink.courtpace.index.core.analytics.PaceAnalytics
import ink.courtpace.index.core.analytics.Ranked
import ink.courtpace.index.core.model.Metric
import ink.courtpace.index.ui.components.AnimatedBar
import ink.courtpace.index.ui.components.DeltaBadge
import ink.courtpace.index.ui.components.ValueBadge
import ink.courtpace.index.ui.glass.GlassSurface
import ink.courtpace.index.ui.theme.PaceTheme
import ink.courtpace.index.ui.theme.accentForSurface
import ink.courtpace.index.ui.theme.readableAccent

@Composable
internal fun RankRow(
    row: Ranked,
    metric: Metric,
    min: Double,
    max: Double,
    live: Boolean,
    speedSource: String?,
    publishedSpeed: Double?,
    sampleNote: String?,
    onClick: () -> Unit,
) {
    val colors = PaceTheme.colors
    val accent = accentForValue(row.value, metric)
    val surfaceAccent = accentForSurface(row.tournament.surface)
    val readableSurface = colors.readableAccent(surfaceAccent)
    val fraction = if (max > min) ((row.value - min) / (max - min)).toFloat() else 0.5f

    GlassSurface(
        modifier =
            Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(20.dp))
                .clickable(onClickLabel = "Open ${row.tournament.name}") { onClick() },
        shape = RoundedCornerShape(20.dp),
        contentPadding = PaddingValues(0.dp),
        elevation = 10.dp,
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
                        .background(accent),
            )
            Row(
                modifier =
                    Modifier
                        .weight(1f)
                        .padding(horizontal = 13.dp, vertical = 12.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Box(
                    Modifier
                        .size(26.dp)
                        .clip(CircleShape)
                        .background(
                            if (row.rank <= 3) {
                                accent.copy(alpha = if (colors.isDark) 0.22f else 0.16f)
                            } else {
                                Color.White.copy(alpha = if (colors.isDark) 0.08f else 0.58f)
                            },
                            CircleShape,
                        ),
                    contentAlignment = Alignment.Center,
                ) {
                    Text(
                        text = row.rank.toString(),
                        style =
                            TextStyle(
                                fontSize = 11.sp,
                                fontWeight = if (row.rank <= 3) FontWeight.Bold else FontWeight.SemiBold,
                                fontFeatureSettings = "tnum",
                            ),
                        color = if (row.rank <= 3) colors.readableAccent(accent) else colors.textDim,
                    )
                }
                Spacer(Modifier.width(11.dp))
                Column(Modifier.weight(1f)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(
                            text = row.tournament.name,
                            style = TextStyle(fontSize = 14.sp, fontWeight = FontWeight.SemiBold),
                            color = colors.text,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.weight(1f, fill = false),
                        )
                        if (live) {
                            Spacer(Modifier.width(6.dp))
                            LivePill()
                        }
                    }
                    Spacer(Modifier.height(4.dp))
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        Row(
                            modifier =
                                Modifier
                                    .clip(CircleShape)
                                    .background(surfaceAccent.copy(alpha = if (colors.isDark) 0.22f else 0.14f), CircleShape)
                                    .padding(horizontal = 6.dp, vertical = 2.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(4.dp),
                        ) {
                            Box(Modifier.size(4.5.dp).background(readableSurface, CircleShape))
                            Text(
                                text = row.tournament.surfaceLabel,
                                style = TextStyle(fontSize = 9.sp, fontWeight = FontWeight.Bold),
                                color = readableSurface,
                            )
                        }
                        Text(
                            text = row.tournament.city,
                            style = TextStyle(fontSize = 11.sp),
                            color = colors.textFaint,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.weight(1f),
                        )
                        DeltaBadge(delta = row.delta, metric = metric)
                    }
                    if (sampleNote != null) {
                        Spacer(Modifier.height(3.dp))
                        Text(
                            text = "SMALL SAMPLE · $sampleNote",
                            style = TextStyle(fontSize = 8.5.sp, fontWeight = FontWeight.Medium, fontFeatureSettings = "tnum"),
                            color = colors.textFaint,
                            maxLines = 1,
                        )
                    }
                    Spacer(Modifier.height(8.dp))
                    AnimatedBar(fraction = fraction, color = accent)
                }
                Spacer(Modifier.width(12.dp))
                Column(horizontalAlignment = Alignment.End) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Column(horizontalAlignment = Alignment.End) {
                            Text(
                                text = PaceAnalytics.format(row.value, metric),
                                style =
                                    TextStyle(
                                        fontSize = 20.sp,
                                        fontWeight = FontWeight.ExtraBold,
                                        letterSpacing = (-0.8).sp,
                                        fontFeatureSettings = "tnum",
                                    ),
                                color = colors.text,
                            )
                            if (metric == Metric.SPEED && speedSource != null) {
                                Text(
                                    text =
                                        when (speedSource) {
                                            "live" -> "LIVE"
                                            "computed" -> "CALC"
                                            else -> "TA"
                                        },
                                    style = TextStyle(fontSize = 8.sp, fontWeight = FontWeight.Bold, letterSpacing = 0.5.sp),
                                    color = colors.textFaint,
                                )
                            }
                        }
                        if (metric == Metric.SPEED && publishedSpeed != null && speedSource != "tennisabstract") {
                            Column(horizontalAlignment = Alignment.End) {
                                Text(
                                    text = PaceAnalytics.format(publishedSpeed, metric),
                                    style =
                                        TextStyle(
                                            fontSize = 14.sp,
                                            fontWeight = FontWeight.SemiBold,
                                            fontFeatureSettings = "tnum",
                                        ),
                                    color = colors.textDim,
                                )
                                Text(
                                    text = "TA",
                                    style = TextStyle(fontSize = 8.sp, fontWeight = FontWeight.Bold, letterSpacing = 0.5.sp),
                                    color = colors.textFaint,
                                )
                            }
                        }
                    }
                    Spacer(Modifier.height(5.dp))
                    ValueBadge(text = PaceAnalytics.label(row.value, metric), color = accent)
                }
            }
        }
    }
}
