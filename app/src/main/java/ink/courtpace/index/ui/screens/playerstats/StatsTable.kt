package ink.courtpace.index.ui.screens

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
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
import ink.courtpace.index.ui.glass.HairLine
import ink.courtpace.index.ui.theme.PaceTheme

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
    Row(modifier = Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Text(
            text = first,
            modifier = Modifier.weight(1f),
            style = TextStyle(fontSize = 11.sp),
            color = colors.textFaint,
        )
        PlayerRankingMetric.entries.forEach { metric ->
            Text(
                text = shortLabel(metric),
                modifier =
                    Modifier
                        .width(VALUE_WIDTH)
                        .clickable(role = Role.Button) { onSelect(metric) }
                        .semantics {
                            stateDescription =
                                if (metric == selected) {
                                    "Selected sort column"
                                } else {
                                    "Sort by " + shortLabel(metric)
                                }
                        }.padding(vertical = 14.dp),
                style = TextStyle(fontSize = 11.sp, fontWeight = FontWeight.SemiBold, textAlign = TextAlign.End),
                color = if (metric == selected) colors.accent else colors.textDim,
            )
        }
    }
}

/** One table row: name on the left, Hold, Break and H+B aligned under the header. Tap for details. */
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
) {
    val colors = PaceTheme.colors
    var expanded by rememberSaveable { mutableStateOf(false) }
    Column(
        modifier =
            Modifier
                .fillMaxWidth()
                .clickable(role = Role.Button) { expanded = !expanded }
                .semantics { stateDescription = if (expanded) "Details expanded" else "Details collapsed" },
    ) {
        Row(
            modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            if (lead != null) {
                Text(
                    text = lead,
                    modifier = Modifier.width(LEAD_WIDTH),
                    style = TextStyle(fontSize = 12.sp),
                    color = colors.textDim,
                )
            }
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = title,
                    style = TextStyle(fontSize = 14.sp, fontWeight = FontWeight.SemiBold),
                    color = colors.text,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Text(
                    text = subtitle,
                    style = TextStyle(fontSize = 11.sp),
                    color = colors.textDim,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            listOf(
                PlayerRankingMetric.HOLD to hold,
                PlayerRankingMetric.BREAK to breakPct,
                PlayerRankingMetric.COMBINED to combined,
            ).forEach { (metric, value) ->
                val active = metric == selected
                Text(
                    text = value?.let { formatNumber(it) } ?: "—",
                    modifier = Modifier.width(VALUE_WIDTH),
                    style =
                        TextStyle(
                            fontSize = if (active) 15.sp else 13.sp,
                            fontWeight = if (active) FontWeight.Bold else FontWeight.Normal,
                            textAlign = TextAlign.End,
                        ),
                    color = if (active) colors.accent else colors.text,
                )
            }
        }
        if (expanded) {
            Text(
                text = details,
                modifier = Modifier.padding(start = if (lead != null) LEAD_WIDTH else 0.dp, bottom = 8.dp),
                style = TextStyle(fontSize = 11.sp, lineHeight = 16.sp),
                color = colors.textDim,
            )
        }
        HairLine()
    }
}
