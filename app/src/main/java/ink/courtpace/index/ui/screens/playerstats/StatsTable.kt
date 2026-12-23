package ink.courtpace.index.ui.screens

import androidx.compose.animation.AnimatedVisibility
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
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ink.courtpace.index.core.playerstats.PlayerRankingMetric
import ink.courtpace.index.ui.glass.GlassSurface
import ink.courtpace.index.ui.glass.HairLine
import ink.courtpace.index.ui.theme.PaceTheme
import ink.courtpace.index.ui.theme.readableAccent
import java.util.Locale

private val LEAD_WIDTH = 34.dp
private val VALUE_WIDTH = 52.dp

private fun shortLabel(metric: PlayerRankingMetric): String =
    when (metric) {
        PlayerRankingMetric.HOLD -> "Hold %"
        PlayerRankingMetric.BREAK -> "Break %"
        PlayerRankingMetric.COMBINED -> "H+B"
    }

@Composable
internal fun StatsHeader(
    first: String,
    selected: PlayerRankingMetric?,
    onSelect: (PlayerRankingMetric) -> Unit,
) {
    val colors = PaceTheme.colors
    val activeTint = colors.readableAccent()
    Row(
        modifier = Modifier.fillMaxWidth().padding(horizontal = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(
            text = first.uppercase(Locale.ROOT),
            modifier = Modifier.weight(1f),
            style = TextStyle(fontSize = 10.sp, fontWeight = FontWeight.SemiBold, letterSpacing = 0.7.sp),
            color = colors.textFaint,
        )
        PlayerRankingMetric.entries.forEach { metric ->
            val isSelected = metric == selected
            Text(
                text = shortLabel(metric),
                modifier =
                    Modifier
                        .width(VALUE_WIDTH)
                        .clickable(role = Role.Button) { onSelect(metric) }
                        .semantics {
                            stateDescription =
                                if (isSelected) {
                                    "Selected sort column"
                                } else {
                                    "Sort by " + shortLabel(metric)
                                }
                        }.padding(vertical = 12.dp),
                style =
                    TextStyle(
                        fontSize = 11.sp,
                        fontWeight = if (isSelected) FontWeight.Bold else FontWeight.SemiBold,
                        textAlign = TextAlign.End,
                    ),
                color = if (isSelected) activeTint else colors.textDim,
            )
        }
    }
}

/** One table row: name on the left, Hold, Break and H+B aligned under the header. Tap for details. */
private const val TOP_THREE_RANK_LIMIT = 3
private val LIGHT_MODE_COUNTRY_BADGE = Color(0xFF0F172A).copy(alpha = 0.07f)

@Composable
internal fun StatsRow(
    lead: String?,
    title: String,
    subtitle: String,
    hold: Double?,
    breakPct: Double?,
    combined: Double?,
    selected: PlayerRankingMetric?,
    details: String,
    ioc: String? = null,
    actionLabel: String? = null,
    onAction: (() -> Unit)? = null,
) {
    val rank = lead?.toIntOrNull()
    val isTopThree = rank != null && rank in 1..TOP_THREE_RANK_LIMIT
    var expanded by rememberSaveable { mutableStateOf(false) }

    GlassSurface(
        modifier =
            Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(16.dp))
                .clickable(role = Role.Button) { expanded = !expanded }
                .semantics { stateDescription = if (expanded) "Details expanded" else "Details collapsed" },
        shape = RoundedCornerShape(16.dp),
        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 9.dp),
        elevation = 4.dp,
    ) {
        Row(
            modifier = Modifier.fillMaxWidth().heightIn(min = 38.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            if (lead != null) {
                PlayerRankLeadBadge(lead = lead, isTopThree = isTopThree)
            }
            PlayerStatsIdentity(
                modifier = Modifier.weight(1f),
                title = title,
                subtitle = subtitle,
                ioc = ioc,
            )
            PlayerStatsMetricValues(
                hold = hold,
                breakPct = breakPct,
                combined = combined,
                selected = selected,
            )
        }
        PlayerStatsDetails(
            expanded = expanded,
            details = details,
            actionLabel = actionLabel,
            onAction = onAction,
        )
    }
}

@Composable
private fun PlayerRankLeadBadge(
    lead: String,
    isTopThree: Boolean,
) {
    val colors = PaceTheme.colors
    val badgeBackground =
        if (isTopThree) {
            colors.accent.copy(alpha = if (colors.isDark) 0.22f else 0.18f)
        } else {
            Color.White.copy(alpha = if (colors.isDark) 0.07f else 0.55f)
        }
    Box(
        modifier = Modifier.width(LEAD_WIDTH),
        contentAlignment = Alignment.CenterStart,
    ) {
        Box(
            modifier = Modifier.size(25.dp).clip(CircleShape).background(badgeBackground, CircleShape),
            contentAlignment = Alignment.Center,
        ) {
            Text(
                text = lead,
                style =
                    TextStyle(
                        fontSize = 11.sp,
                        fontWeight = if (isTopThree) FontWeight.Bold else FontWeight.SemiBold,
                        fontFeatureSettings = "tnum",
                    ),
                color = if (isTopThree) colors.readableAccent() else colors.textDim,
            )
        }
    }
}

@Composable
private fun PlayerStatsIdentity(
    modifier: Modifier,
    title: String,
    subtitle: String,
    ioc: String?,
) {
    val colors = PaceTheme.colors
    Column(modifier = modifier, verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(5.dp),
        ) {
            Text(
                text = title,
                style = TextStyle(fontSize = 13.5.sp, fontWeight = FontWeight.SemiBold),
                color = colors.text,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.weight(1f, fill = false),
            )
            if (!ioc.isNullOrBlank()) {
                Text(
                    text = ioc.uppercase(Locale.ROOT),
                    style = TextStyle(fontSize = 9.sp, fontWeight = FontWeight.Bold, letterSpacing = 0.4.sp),
                    color = colors.textDim,
                    modifier =
                        Modifier
                            .clip(RoundedCornerShape(5.dp))
                            .background(if (colors.isDark) Color.White.copy(alpha = 0.10f) else LIGHT_MODE_COUNTRY_BADGE)
                            .padding(horizontal = 4.dp, vertical = 1.dp),
                )
            }
        }
        Text(
            text = subtitle,
            style = TextStyle(fontSize = 11.sp, fontFeatureSettings = "tnum"),
            color = colors.textDim,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

@Composable
private fun PlayerStatsMetricValues(
    hold: Double?,
    breakPct: Double?,
    combined: Double?,
    selected: PlayerRankingMetric?,
) {
    val values =
        listOf(
            PlayerRankingMetric.HOLD to hold,
            PlayerRankingMetric.BREAK to breakPct,
            PlayerRankingMetric.COMBINED to combined,
        )
    val activeTint = PaceTheme.colors.readableAccent()
    values.forEach { (metric, value) ->
        val active = metric == selected
        Text(
            text = value?.let { formatNumber(it) } ?: "—",
            modifier = Modifier.width(VALUE_WIDTH),
            style =
                TextStyle(
                    fontSize = if (active) 14.5.sp else 12.5.sp,
                    fontWeight = if (active) FontWeight.Bold else FontWeight.Medium,
                    textAlign = TextAlign.End,
                    fontFeatureSettings = "tnum",
                ),
            color = if (active) activeTint else PaceTheme.colors.text,
        )
    }
}

@Composable
private fun PlayerStatsDetails(
    expanded: Boolean,
    details: String,
    actionLabel: String? = null,
    onAction: (() -> Unit)? = null,
) {
    val colors = PaceTheme.colors
    AnimatedVisibility(visible = expanded) {
        Column(modifier = Modifier.fillMaxWidth().padding(top = 8.dp)) {
            HairLine()
            Spacer(Modifier.height(7.dp))
            Text(
                text = details,
                modifier =
                    Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(10.dp))
                        .background(Color.White.copy(alpha = if (colors.isDark) 0.05f else 0.45f))
                        .border(
                            1.dp,
                            Color.White.copy(alpha = if (colors.isDark) 0.08f else 0.70f),
                            RoundedCornerShape(10.dp),
                        ).padding(horizontal = 10.dp, vertical = 8.dp),
                style = TextStyle(fontSize = 11.sp, lineHeight = 16.sp, fontFeatureSettings = "tnum"),
                color = colors.textDim,
            )
            if (actionLabel != null && onAction != null) {
                Spacer(Modifier.height(8.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.End,
                ) {
                    Text(
                        text = actionLabel,
                        style = TextStyle(fontSize = 11.5.sp, fontWeight = FontWeight.SemiBold),
                        color = colors.readableAccent(),
                        modifier =
                            Modifier
                                .clip(RoundedCornerShape(10.dp))
                                .background(colors.accent.copy(alpha = if (colors.isDark) 0.18f else 0.13f))
                                .clickable(role = Role.Button) { onAction() }
                                .padding(horizontal = 10.dp, vertical = 6.dp),
                    )
                }
            }
        }
    }
}
