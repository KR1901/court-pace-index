package ink.courtpace.index.ui.screens

import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.ScrollState
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.asPaddingValues
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBars
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ink.courtpace.index.core.analytics.PaceAnalytics
import ink.courtpace.index.core.analytics.Ranked
import ink.courtpace.index.core.data.PaceData
import ink.courtpace.index.core.live.AceRating
import ink.courtpace.index.core.model.LiveEvent
import ink.courtpace.index.core.model.Metric
import ink.courtpace.index.core.model.Surface
import ink.courtpace.index.core.model.Tournament
import ink.courtpace.index.ui.components.AnimatedBar
import ink.courtpace.index.ui.components.DeltaBadge
import ink.courtpace.index.ui.components.MetricToggle
import ink.courtpace.index.ui.components.SeasonStepper
import ink.courtpace.index.ui.components.SourceLine
import ink.courtpace.index.ui.components.StatTile
import ink.courtpace.index.ui.components.ValueBadge
import ink.courtpace.index.ui.glass.GlassChip
import ink.courtpace.index.ui.glass.GlassNote
import ink.courtpace.index.ui.glass.GlassSurface
import ink.courtpace.index.ui.glass.HairLine
import ink.courtpace.index.ui.glass.LocalTabBarInset
import ink.courtpace.index.ui.glass.SectionLabel
import ink.courtpace.index.ui.theme.PaceTheme
import ink.courtpace.index.ui.theme.accentFor
import ink.courtpace.index.ui.theme.accentForBand
import ink.courtpace.index.ui.theme.accentForSurface

fun accentForValue(
    value: Double,
    metric: Metric,
): Color =
    when (metric) {
        Metric.CPI -> accentFor(PaceAnalytics.category(value))
        Metric.SPEED -> accentForBand(PaceAnalytics.speedBand(value))
    }

@Composable
fun BoardScreen(
    data: PaceData,
    season: Int,
    metric: Metric,
    surfaces: Set<Surface>,
    seasons: List<Int>,
    onSeason: (Int) -> Unit,
    onMetric: (Metric) -> Unit,
    onSurface: (Surface?) -> Unit,
    onOpen: (Tournament) -> Unit,
    refreshing: Boolean,
    onRefresh: () -> Unit,
    statusNote: String?,
    liveAceByEvent: Map<String, ink.courtpace.index.core.live.AceRating.Result> = emptyMap(),
    liveProgressByEvent: Map<String, String> = emptyMap(),
    scrollState: ScrollState = rememberScrollState(),
) {
    val colors = PaceTheme.colors
    val comparableSpeedSources = if (metric == Metric.SPEED) setOf("computed", "live") else null
    val ranking =
        PaceAnalytics.ranking(
            data,
            season,
            metric,
            surfaces,
            speedSources = comparableSpeedSources,
        )
    val taOnlyRanking =
        if (metric == Metric.SPEED) {
            PaceAnalytics.ranking(data, season, metric, surfaces, speedSources = setOf("tennisabstract"))
        } else {
            emptyList()
        }
    val top = ranking.firstOrNull()
    val bottom = ranking.lastOrNull()
    val average =
        PaceAnalytics.average(
            data,
            season,
            metric,
            speedSources = comparableSpeedSources,
            surfaces = surfaces,
        )
    val speedSourceCounts =
        if (metric == Metric.SPEED) {
            data
                .entries(season, metric)
                .filter { surfaces.isEmpty() || it.first.surface in surfaces }
                .groupingBy { (tournament, _) ->
                    data.speedSource(tournament.id, season)
                }.eachCount()
        } else {
            emptyMap()
        }

    val statusTop = WindowInsets.statusBars.asPaddingValues().calculateTopPadding()
    Column(
        Modifier
            .fillMaxWidth()
            // The inset lives inside the scroll content, not on the viewport: otherwise the
            // viewport stops at the status bar and nothing can ever scroll under it.
            .verticalScroll(scrollState)
            .padding(horizontal = 20.dp),
    ) {
        Spacer(Modifier.height(statusTop + 14.dp))
        Text(
            text = "ATP TOUR · COURT SPEED",
            style = TextStyle(fontSize = 10.5.sp, fontWeight = FontWeight.SemiBold, letterSpacing = 2.sp),
            color = colors.textFaint,
        )
        Spacer(Modifier.height(6.dp))
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                text =
                    when (metric) {
                        Metric.CPI -> "Court Pace Index"
                        Metric.SPEED -> "Surface speed"
                    },
                style =
                    TextStyle(
                        fontSize = 30.sp,
                        lineHeight = 34.sp,
                        fontWeight = FontWeight.Bold,
                        letterSpacing = (-1.1).sp,
                    ),
                color = colors.text,
                modifier = Modifier.weight(1f),
            )
            RefreshButton(refreshing = refreshing, onClick = onRefresh)
        }
        Spacer(Modifier.height(5.dp))
        Text(
            text =
                when (metric) {
                    Metric.CPI -> {
                        "Physical bounce readings from Hawk-Eye, ${ranking.size} events in $season."
                    }

                    Metric.SPEED -> {
                        "${ranking.size} CALC/LIVE ratings and ${taOnlyRanking.size} TA-only references in $season."
                    }
                },
            style = TextStyle(fontSize = 13.sp, lineHeight = 18.sp),
            color = colors.textDim,
        )

        Spacer(Modifier.height(18.dp))
        Row(
            Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            SeasonStepper(seasons = seasons, selected = season, onChange = onSeason)
            MetricToggle(metric = metric, onChange = onMetric)
        }

        Spacer(Modifier.height(14.dp))
        Row(
            modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            GlassChip(
                text = "All",
                selected = surfaces.isEmpty(),
                onClick = { onSurface(null) },
                modifier =
                    Modifier.semantics {
                        stateDescription = if (surfaces.isEmpty()) "All surfaces selected" else "All surfaces not selected"
                    },
                selectionRole = Role.Button,
            )
            // Only surfaces with readings this season: a filter that can only return an
            // empty list is a dead end.
            data.surfacesPresent(season, metric).forEach { surface ->
                GlassChip(
                    text = surface.label,
                    selected = surface in surfaces,
                    onClick = { onSurface(surface) },
                )
            }
        }

        if (top != null && bottom != null && average != null) {
            Spacer(Modifier.height(18.dp))
            GlassSurface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(30.dp),
                contentPadding = PaddingValues(20.dp),
            ) {
                Row(Modifier.fillMaxWidth()) {
                    StatTile(
                        label = "Fastest",
                        value = PaceAnalytics.format(top.value, metric),
                        caption = top.tournament.name,
                        color = accentForValue(top.value, metric),
                        modifier = Modifier.weight(1f),
                    )
                    StatTile(
                        label = "Slowest",
                        value = PaceAnalytics.format(bottom.value, metric),
                        caption = bottom.tournament.name,
                        color = accentForValue(bottom.value, metric),
                        modifier = Modifier.weight(1f),
                    )
                    StatTile(
                        label = if (metric == Metric.SPEED) "CALC / LIVE avg" else "Field average",
                        value = PaceAnalytics.format(average, metric),
                        caption =
                            if (metric == Metric.SPEED) {
                                "${speedSourceCounts["computed"] ?: 0} CALC · " +
                                    "${speedSourceCounts["live"] ?: 0} LIVE · " +
                                    "${speedSourceCounts["tennisabstract"] ?: 0} TA-only"
                            } else {
                                "${ranking.size} events"
                            },
                        color = colors.text,
                        modifier = Modifier.weight(1f),
                    )
                }
            }
        }

        if (metric == Metric.SPEED) {
            val pending = data.liveEvents(season, metric)
            if (pending.isNotEmpty()) {
                Spacer(Modifier.height(22.dp))
                SectionLabel(text = "Live now")
                Spacer(Modifier.height(10.dp))
                pending.forEach { (tournament, event) ->
                    val liveReading = data.liveReading(tournament.id, event.s)
                    LivePendingRow(
                        tournament = tournament,
                        event = event,
                        datasetRating = liveReading?.speed,
                        datasetMatches = liveReading?.matches,
                        pace = null,
                        ace = liveAceByEvent[tournament.id],
                        progress = liveProgressByEvent[tournament.id],
                        note = null,
                        onClick = { onOpen(tournament) },
                    )
                    Spacer(Modifier.height(8.dp))
                }
            }
        }

        Spacer(Modifier.height(22.dp))
        Row(verticalAlignment = Alignment.CenterVertically) {
            SectionLabel(
                text =
                    when (metric) {
                        Metric.CPI -> {
                            if (surfaces.isEmpty()) "Ranked" else surfaces.joinToString(" + ") { it.label } + " only"
                        }

                        Metric.SPEED -> {
                            if (surfaces.isEmpty()) {
                                "CALC / LIVE ranked"
                            } else {
                                surfaces.joinToString(" + ") { it.label } + " CALC / LIVE"
                            }
                        }
                    },
                modifier = Modifier.weight(1f),
            )
            Text(
                text = "tap for history",
                style = TextStyle(fontSize = 10.sp),
                color = colors.textFaint,
            )
        }
        Spacer(Modifier.height(10.dp))

        if (ranking.isEmpty()) {
            GlassNote(
                if (metric == Metric.SPEED && taOnlyRanking.isNotEmpty()) {
                    "No CALC/LIVE readings for this filter. TA-only references are listed separately below."
                } else {
                    "No $season readings for this filter. Try another season or surface."
                },
            )
        } else {
            val min = ranking.minOf { it.value }
            val max = ranking.maxOf { it.value }
            ranking.forEach { row ->
                val source = if (metric == Metric.SPEED) data.speedSource(row.tournament.id, season) else null
                val reading = if (metric == Metric.SPEED) data.reading(row.tournament.id, season) else null
                val adjustedSides = reading?.adjustedServerSides
                val smallSampleNote =
                    if (
                        reading != null &&
                        source == "computed" &&
                        adjustedSides != null &&
                        adjustedSides in 1 until PaceAnalytics.STABLE_SPEED_SAMPLE_SERVER_SIDES
                    ) {
                        "${reading.matches ?: "?"} matches · $adjustedSides adjusted sides"
                    } else {
                        null
                    }
                RankRow(
                    row = row,
                    metric = metric,
                    min = min,
                    max = max,
                    live = metric == Metric.SPEED && data.isLive(row.tournament.id, season),
                    speedSource = source,
                    publishedSpeed = if (metric == Metric.SPEED) data.publishedSpeed(row.tournament.id, season) else null,
                    sampleNote = smallSampleNote,
                    onClick = { onOpen(row.tournament) },
                )
                Spacer(Modifier.height(8.dp))
            }
        }

        if (metric == Metric.SPEED && taOnlyRanking.isNotEmpty()) {
            Spacer(Modifier.height(18.dp))
            SectionLabel(text = "TA-only references")
            Spacer(Modifier.height(5.dp))
            Text(
                text =
                    "Published Tennis Abstract values are shown separately. They are not ranked against CALC " +
                        "because the two source populations are normalised independently.",
                style = TextStyle(fontSize = 11.sp, lineHeight = 15.sp),
                color = colors.textFaint,
            )
            Spacer(Modifier.height(10.dp))
            val taMin = taOnlyRanking.minOf { it.value }
            val taMax = taOnlyRanking.maxOf { it.value }
            taOnlyRanking.forEach { row ->
                RankRow(
                    row = row,
                    metric = metric,
                    min = taMin,
                    max = taMax,
                    live = false,
                    speedSource = "tennisabstract",
                    publishedSpeed = null,
                    sampleNote = null,
                    onClick = { onOpen(row.tournament) },
                )
                Spacer(Modifier.height(8.dp))
            }
        }

        if (statusNote != null) {
            Spacer(Modifier.height(12.dp))
            GlassNote(statusNote)
        }

        Spacer(Modifier.height(16.dp))
        SourceLine(
            text =
                when (metric) {
                    Metric.CPI -> {
                        "Court Pace Index from the courtspeed.com database, compiled from ATP and " +
                            "Tennis TV broadcast data. Centre-court readings."
                    }

                    Metric.SPEED -> {
                        "CALC/LIVE is the calibrated server/returner-adjusted rating; original TA values " +
                            "are shown beside CALC rows where available and otherwise in a separate reference list. " +
                            "The two sources are not mixed in one ranking. 1.00 = tour average within each source."
                    }
                },
        )
        Spacer(Modifier.height(LocalTabBarInset.current))
    }
}

/** 2026-11-02 -> 2 Nov, so the row reads like prose rather than a timestamp. */
internal fun prettyDate(iso: String): String =
    runCatching {
        val date = java.time.LocalDate.parse(iso)
        "${date.dayOfMonth} ${date.month.getDisplayName(java.time.format.TextStyle.SHORT, java.util.Locale.UK)}"
    }.getOrDefault(iso)

/** Red dot plus LIVE. Deliberately the only red in the interface. */
@Composable
internal fun LivePill(modifier: Modifier = Modifier) {
    val colors = PaceTheme.colors
    Row(
        modifier =
            modifier
                .clip(RoundedCornerShape(50))
                .background(colors.danger.copy(alpha = 0.16f))
                .padding(horizontal = 7.dp, vertical = 2.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(Modifier.size(5.dp).clip(CircleShape).background(colors.danger))
        Spacer(Modifier.width(4.dp))
        Text(
            text = "LIVE",
            style = TextStyle(fontSize = 8.5.sp, fontWeight = FontWeight.Bold, letterSpacing = 0.6.sp),
            color = colors.danger,
        )
    }
}

internal fun adjustmentIssueLabel(reason: String): String =
    when {
        reason.startsWith("no server serve profile or returner") -> "both profiles missing"
        reason.startsWith("no server serve profile") -> "no server profile"
        reason.startsWith("no returner concession profile") -> "no returner profile"
        reason.startsWith("zero or invalid expected aces") -> "zero expected aces"
        reason.startsWith("invalid ace/service-point") -> "invalid match stats"
        reason.startsWith("invalid expected-aces") -> "invalid expectation"
        else -> reason.take(32)
    }

internal fun missingReasonLabel(reason: String): String =
    when {
        reason.contains("HTTP 404", ignoreCase = true) -> {
            "no feed record"
        }

        reason.contains("HTTP 403", ignoreCase = true) -> {
            "HTTP 403 " + reason.substringAfter("HTTP 403").take(62)
        }

        reason.contains("HTTP 429", ignoreCase = true) -> {
            "HTTP 429 " + reason.substringAfter("HTTP 429").take(62)
        }

        reason.contains("HTTP 5", ignoreCase = true) -> {
            "server error " + reason.substringAfter("HTTP 5").take(62)
        }

        reason.contains("timeout", ignoreCase = true) -> {
            "timeout"
        }

        reason.contains("setStats.set0", ignoreCase = true) -> {
            "no full-match stats"
        }

        reason.contains("padding", ignoreCase = true) ||
            reason.contains("cipher", ignoreCase = true) -> {
            "decode failure"
        }

        else -> {
            reason.substringAfterLast(": ").take(34).ifBlank { "unavailable" }
        }
    }
