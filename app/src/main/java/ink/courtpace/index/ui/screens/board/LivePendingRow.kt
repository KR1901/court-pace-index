package ink.courtpace.index.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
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
import ink.courtpace.index.core.live.AceRating
import ink.courtpace.index.core.model.LiveEvent
import ink.courtpace.index.core.model.Tournament
import ink.courtpace.index.ui.glass.GlassSurface
import ink.courtpace.index.ui.theme.PaceTheme

private const val MAX_DISPLAYED_ADJUSTMENT_ISSUES = 4
private const val PERCENTAGE_SCALE = 100

/**
 * An event being played right now that has no rating yet. It is listed rather than hidden,
 * and it says why there is no number instead of showing a placeholder that looks like data.
 */
@Suppress("detekt:CyclomaticComplexMethod")
// Keep the multi-branch status summary together so every live-data state is rendered consistently.
@Composable
internal fun LivePendingRow(
    tournament: Tournament,
    event: LiveEvent,
    datasetRating: Double?,
    datasetMatches: Int?,
    pace: ink.courtpace.index.core.live.AtpResultsParser.LivePace?,
    ace: ink.courtpace.index.core.live.AceRating.Result?,
    progress: String?,
    note: String?,
    onClick: () -> Unit,
) {
    val colors = PaceTheme.colors
    GlassSurface(
        modifier =
            Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(22.dp))
                .clickable(onClickLabel = "Open ${tournament.name}") { onClick() },
        shape = RoundedCornerShape(22.dp),
        contentPadding = PaddingValues(14.dp),
        elevation = 14.dp,
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(
                Modifier.size(26.dp).clip(CircleShape).background(colors.danger.copy(alpha = 0.16f)),
                contentAlignment = Alignment.Center,
            ) {
                Box(Modifier.size(7.dp).clip(CircleShape).background(colors.danger))
            }
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        text = tournament.name,
                        style = TextStyle(fontSize = 14.sp, fontWeight = FontWeight.SemiBold),
                        color = colors.text,
                        maxLines = 1,
                    )
                    Spacer(Modifier.width(6.dp))
                    LivePill()
                }
                Spacer(Modifier.height(3.dp))
                Text(
                    text =
                        buildString {
                            append(event.round ?: "In progress")
                            event.start?.let { start ->
                                append(" · since ")
                                append(prettyDate(start))
                            }
                            if (datasetRating != null) {
                                append(" · live speed ")
                                append(String.format(java.util.Locale.UK, "%.2f", datasetRating))
                                if (ace != null) {
                                    append(" · ")
                                    append(ace.matches)
                                    append("/")
                                    append(ace.discoveredMatches)
                                    append(" completed")
                                    if (tournament.id == "daviscupfinal8") append(" · TML Final 8")
                                    append(" · ")
                                    append(ace.adjustedServerSides)
                                    append("/")
                                    append(ace.totalServerSides)
                                    append(" server sides adjusted")
                                    if (ace.matches < AceRating.EARLY_SAMPLE_MATCH_THRESHOLD) {
                                        append(" · early sample")
                                    }
                                    if (ace.adjustmentIssues.isNotEmpty()) {
                                        append("\nNot adjusted: ")
                                        append(
                                            ace.adjustmentIssues.take(MAX_DISPLAYED_ADJUSTMENT_ISSUES).joinToString("; ") { issue ->
                                                val id = issue.matchId?.let { "$it " }.orEmpty()
                                                "$id${issue.server} → ${issue.returner} (${adjustmentIssueLabel(issue.reason)})"
                                            },
                                        )
                                        if (ace.adjustmentIssues.size > MAX_DISPLAYED_ADJUSTMENT_ISSUES) {
                                            append(" +")
                                            append(ace.adjustmentIssues.size - MAX_DISPLAYED_ADJUSTMENT_ISSUES)
                                            append(" more")
                                        }
                                    }
                                    if (ace.inProgressMatches > 0) {
                                        append(" · ")
                                        append(ace.inProgressMatches)
                                        append(" live excluded")
                                    }
                                    if (ace.walkoversExcluded > 0) {
                                        append(" · ")
                                        append(ace.walkoversExcluded)
                                        append(" walkovers/no-play excluded")
                                    }
                                    if (ace.missingMatchIds.isNotEmpty()) {
                                        append("\nMissing: ")
                                        append(
                                            ace.missingMatchIds.take(2).joinToString(", ") { id ->
                                                val reason = ace.missingReasons[id].orEmpty()
                                                val shortReason = missingReasonLabel(reason)
                                                "$id ($shortReason)"
                                            },
                                        )
                                        if (ace.missingMatchIds.size > 2) {
                                            append(" +")
                                            append(ace.missingMatchIds.size - 2)
                                            append(" more")
                                        }
                                    }
                                } else if (datasetMatches != null && datasetMatches > 0) {
                                    append(" · ")
                                    append(datasetMatches)
                                    append(" matches")
                                    if (tournament.id == "daviscupfinal8") {
                                        append(" · TML Final 8")
                                    }
                                }
                            } else if (ace != null) {
                                append(" · ")
                                append(ace.matches)
                                append(" matches · live speed ")
                                append(String.format(java.util.Locale.UK, "%.2f", ace.rating))
                            } else if (pace?.rating != null) {
                                append(" · ")
                                append(pace.matches)
                                append(" matches · live pace ")
                                append(String.format(java.util.Locale.UK, "%.2f", pace.rating))
                            } else if (pace != null) {
                                append(" · ")
                                append(pace.matches)
                                append(" matches · ")
                                append(String.format(java.util.Locale.UK, "%.0f", pace.tiebreakShare * PERCENTAGE_SCALE))
                                append("% tie-break sets")
                            } else if (progress != null) {
                                append(" · ")
                                append(progress)
                            } else if (note != null) {
                                append(" · ")
                                append(note)
                            } else {
                                append(" · tap reload to read the ATP results page")
                            }
                        },
                    style = TextStyle(fontSize = 11.sp),
                    color = colors.textDim,
                    maxLines = if (ace?.adjustmentIssues?.isNotEmpty() == true) 6 else 3,
                )
            }
        }
    }
}
