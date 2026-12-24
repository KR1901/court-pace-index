package ink.courtpace.index.ui.screens

import androidx.compose.foundation.ScrollState
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.asPaddingValues
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBars
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Text
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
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
import ink.courtpace.index.core.model.LiveEvent
import ink.courtpace.index.core.model.Metric
import ink.courtpace.index.core.model.Surface
import ink.courtpace.index.core.model.Tournament
import ink.courtpace.index.ui.ThemeMode
import ink.courtpace.index.ui.components.MetricToggle
import ink.courtpace.index.ui.components.SeasonStepper
import ink.courtpace.index.ui.components.SourceLine
import ink.courtpace.index.ui.components.StatTile
import ink.courtpace.index.ui.glass.GlassChip
import ink.courtpace.index.ui.glass.GlassNote
import ink.courtpace.index.ui.glass.GlassSurface
import ink.courtpace.index.ui.glass.LocalTabBarInset
import ink.courtpace.index.ui.glass.SectionLabel
import ink.courtpace.index.ui.theme.PaceTheme
import ink.courtpace.index.ui.theme.accentFor
import ink.courtpace.index.ui.theme.accentForBand
import ink.courtpace.index.ui.theme.readableAccent
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter

fun accentForValue(
    value: Double,
    metric: Metric,
): Color =
    when (metric) {
        Metric.CPI -> accentFor(PaceAnalytics.category(value))
        Metric.SPEED -> accentForBand(PaceAnalytics.speedBand(value))
    }

internal enum class BoardSortOrder(
    val label: String,
) {
    FASTEST("Fastest ↓"),
    SLOWEST("Slowest ↑"),
    YOY("YoY Δ"),
}

internal fun filterAndSortBoardRows(
    rows: List<Ranked>,
    query: String,
    sortOrder: BoardSortOrder,
    favoritesOnly: Boolean = false,
    favoriteIds: Set<String> = emptySet(),
): List<Ranked> {
    val trimmed = query.trim().lowercase()
    return rows
        .filter { row ->
            (!favoritesOnly || row.tournament.id in favoriteIds) &&
                (
                    trimmed.isEmpty() ||
                        row.tournament.name
                            .lowercase()
                            .contains(trimmed) ||
                        row.tournament.location
                            .lowercase()
                            .contains(trimmed) ||
                        row.tournament.surfaceLabel
                            .lowercase()
                            .contains(trimmed)
                )
        }.let { list ->
            when (sortOrder) {
                BoardSortOrder.FASTEST -> list
                BoardSortOrder.SLOWEST -> list.reversed()
                BoardSortOrder.YOY -> list.sortedByDescending { it.delta ?: Double.NEGATIVE_INFINITY }
            }
        }
}

internal fun filterLiveBoardRows(
    rows: List<Pair<Tournament, LiveEvent>>,
    query: String,
    surfaces: Set<Surface>,
    favoritesOnly: Boolean,
    favoriteIds: Set<String>,
): List<Pair<Tournament, LiveEvent>> {
    val trimmed = query.trim().lowercase()
    return rows.filter { (tournament, _) ->
        (!favoritesOnly || tournament.id in favoriteIds) &&
            (surfaces.isEmpty() || tournament.surface in surfaces) &&
            (
                trimmed.isEmpty() ||
                    tournament.name.lowercase().contains(trimmed) ||
                    tournament.location.lowercase().contains(trimmed) ||
                    tournament.surfaceLabel.lowercase().contains(trimmed)
            )
    }
}

@Suppress("CyclomaticComplexMethod")
@OptIn(ExperimentalMaterial3Api::class)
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
    themeMode: ThemeMode = ThemeMode.SYSTEM,
    onCycleTheme: (() -> Unit)? = null,
    onOpenMethod: (() -> Unit)? = null,
    lastRefreshedAt: Instant? = null,
    favoriteIds: Set<String> = emptySet(),
) {
    val colors = PaceTheme.colors
    var search by remember { mutableStateOf("") }
    var sortOrder by remember { mutableStateOf(BoardSortOrder.FASTEST) }
    var favoritesOnly by remember { mutableStateOf(false) }
    val listState =
        rememberLazyListState(
            initialFirstVisibleItemScrollOffset = scrollState.value,
        )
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
    val refreshedSuffix =
        remember(lastRefreshedAt) {
            lastRefreshedAt
                ?.let {
                    " · synced " +
                        DateTimeFormatter
                            .ofPattern("HH:mm")
                            .withZone(ZoneId.systemDefault())
                            .format(it)
                }.orEmpty()
        }
    val effectiveFavoritesOnly = favoritesOnly && favoriteIds.isNotEmpty()
    val filteredRanking =
        remember(ranking, search, sortOrder, effectiveFavoritesOnly, favoriteIds) {
            filterAndSortBoardRows(
                rows = ranking,
                query = search,
                sortOrder = sortOrder,
                favoritesOnly = effectiveFavoritesOnly,
                favoriteIds = favoriteIds,
            )
        }
    val filteredTaRanking =
        remember(taOnlyRanking, search, effectiveFavoritesOnly, favoriteIds) {
            filterAndSortBoardRows(
                rows = taOnlyRanking,
                query = search,
                sortOrder = BoardSortOrder.FASTEST,
                favoritesOnly = effectiveFavoritesOnly,
                favoriteIds = favoriteIds,
            )
        }
    val pendingLive =
        if (metric == Metric.SPEED) {
            filterLiveBoardRows(
                data.liveEvents(season, metric),
                search,
                surfaces,
                effectiveFavoritesOnly,
                favoriteIds,
            )
        } else {
            emptyList()
        }
    val min = ranking.minOfOrNull { it.value } ?: 0.0
    val max = ranking.maxOfOrNull { it.value } ?: 1.0
    val taMin = taOnlyRanking.minOfOrNull { it.value } ?: 0.0
    val taMax = taOnlyRanking.maxOfOrNull { it.value } ?: 1.0

    PullToRefreshBox(
        isRefreshing = refreshing,
        onRefresh = onRefresh,
        modifier = Modifier.fillMaxSize(),
    ) {
        LazyColumn(
            state = listState,
            modifier = Modifier.fillMaxSize(),
            contentPadding =
                PaddingValues(
                    start = 20.dp,
                    top = statusTop + 14.dp,
                    end = 20.dp,
                    bottom = LocalTabBarInset.current,
                ),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            item(key = "header") {
                Column {
                    ScreenTitle(
                        title =
                            when (metric) {
                                Metric.CPI -> "Court Pace Index"
                                Metric.SPEED -> "Surface speed"
                            },
                    ) {
                        Row(
                            horizontalArrangement = Arrangement.spacedBy(6.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            if (onCycleTheme != null) {
                                Box(
                                    modifier =
                                        Modifier
                                            .clip(CircleShape)
                                            .background(Color.White.copy(alpha = if (colors.isDark) 0.08f else 0.62f), CircleShape)
                                            .border(1.dp, Color.White.copy(alpha = if (colors.isDark) 0.14f else 0.90f), CircleShape)
                                            .clickable(role = Role.Button, onClickLabel = "Switch color theme") { onCycleTheme() }
                                            .padding(horizontal = 9.dp, vertical = 6.dp),
                                ) {
                                    Text(
                                        text = themeMode.label,
                                        style = TextStyle(fontSize = 10.5.sp, fontWeight = FontWeight.SemiBold),
                                        color = colors.textDim,
                                    )
                                }
                            }
                            if (onOpenMethod != null) {
                                Box(
                                    modifier =
                                        Modifier
                                            .size(32.dp)
                                            .clip(CircleShape)
                                            .background(Color.White.copy(alpha = if (colors.isDark) 0.08f else 0.62f), CircleShape)
                                            .border(1.dp, Color.White.copy(alpha = if (colors.isDark) 0.14f else 0.90f), CircleShape)
                                            .clickable(role = Role.Button, onClickLabel = "Open method and sources") { onOpenMethod() },
                                    contentAlignment = Alignment.Center,
                                ) {
                                    Text(
                                        text = "i",
                                        style = TextStyle(fontSize = 12.sp, fontWeight = FontWeight.Bold),
                                        color = colors.textDim,
                                    )
                                }
                            }
                            RefreshButton(refreshing = refreshing, onClick = onRefresh)
                        }
                    }
                    Text(
                        text =
                            when (metric) {
                                Metric.CPI -> "${ranking.size} Hawk-Eye readings · $season$refreshedSuffix"
                                Metric.SPEED -> "${ranking.size} CALC/LIVE · ${taOnlyRanking.size} TA-only · $season$refreshedSuffix"
                            },
                        style = TextStyle(fontSize = 12.sp, fontFeatureSettings = "tnum"),
                        color = colors.textDim,
                    )
                    Spacer(Modifier.height(16.dp))
                    Row(
                        Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween,
                    ) {
                        SeasonStepper(seasons = seasons, selected = season, onChange = onSeason)
                        MetricToggle(metric = metric, onChange = onMetric)
                    }
                    Spacer(Modifier.height(12.dp))
                    Row(
                        modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        GlassChip(
                            text = "All",
                            selected = surfaces.isEmpty() && !effectiveFavoritesOnly,
                            onClick = {
                                favoritesOnly = false
                                onSurface(null)
                            },
                            modifier =
                                Modifier.semantics {
                                    stateDescription = if (surfaces.isEmpty()) "All surfaces selected" else "All surfaces not selected"
                                },
                            selectionRole = Role.Button,
                        )
                        if (favoriteIds.isNotEmpty()) {
                            GlassChip(
                                text = "★ Saved · ${favoriteIds.size}",
                                selected = effectiveFavoritesOnly,
                                onClick = { favoritesOnly = !favoritesOnly },
                                selectionRole = Role.Button,
                            )
                        }
                        data.surfacesPresent(season, metric).forEach { surface ->
                            GlassChip(
                                text = surface.label,
                                selected = surface in surfaces,
                                onClick = { onSurface(surface) },
                            )
                        }
                    }
                }
            }

            if (top != null && bottom != null && average != null) {
                item(key = "snapshot") {
                    val dividerColor = if (colors.isDark) Color.White.copy(alpha = 0.09f) else Color(0xFF0F172A).copy(alpha = 0.08f)
                    val slowestAccent = accentForValue(bottom.value, metric)
                    val fastestAccent = accentForValue(top.value, metric)
                    Column {
                        Spacer(Modifier.height(8.dp))
                        GlassSurface(
                            modifier = Modifier.fillMaxWidth(),
                            shape = RoundedCornerShape(26.dp),
                            contentPadding = PaddingValues(18.dp),
                            elevation = 16.dp,
                        ) {
                            SectionLabel("SEASON SNAPSHOT · $season")
                            Spacer(Modifier.height(10.dp))
                            Row(
                                modifier = Modifier.fillMaxWidth().height(IntrinsicSize.Min),
                                horizontalArrangement = Arrangement.spacedBy(10.dp),
                            ) {
                                StatTile(
                                    label = "Fastest",
                                    value = PaceAnalytics.format(top.value, metric),
                                    caption = top.tournament.name,
                                    color = fastestAccent,
                                    modifier = Modifier.weight(1f),
                                )
                                Box(Modifier.width(1.dp).fillMaxHeight().background(dividerColor))
                                StatTile(
                                    label = "Slowest",
                                    value = PaceAnalytics.format(bottom.value, metric),
                                    caption = bottom.tournament.name,
                                    color = slowestAccent,
                                    modifier = Modifier.weight(1f),
                                )
                                Box(Modifier.width(1.dp).fillMaxHeight().background(dividerColor))
                                StatTile(
                                    label = if (metric == Metric.SPEED) "CALC / LIVE avg" else "Field average",
                                    value = PaceAnalytics.format(average, metric),
                                    caption =
                                        if (metric == Metric.SPEED) {
                                            "${speedSourceCounts["computed"] ?: 0} CALC · ${speedSourceCounts["live"] ?: 0} LIVE"
                                        } else {
                                            "${ranking.size} events"
                                        },
                                    color = colors.text,
                                    modifier = Modifier.weight(1f),
                                )
                            }
                            Spacer(Modifier.height(12.dp))
                            Box(
                                modifier =
                                    Modifier
                                        .fillMaxWidth()
                                        .height(6.dp)
                                        .clip(CircleShape)
                                        .background(Brush.horizontalGradient(listOf(slowestAccent, fastestAccent))),
                            )
                        }
                    }
                }
            }

            if (pendingLive.isNotEmpty()) {
                item(key = "live_header") {
                    Column {
                        Spacer(Modifier.height(12.dp))
                        SectionLabel(text = "Live now")
                    }
                }
                items(
                    items = pendingLive,
                    key = { (tournament, _) -> "live_${tournament.id}" },
                ) { (tournament, event) ->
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
                }
            }

            item(key = "ranked_controls") {
                Column {
                    Spacer(Modifier.height(12.dp))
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
                    BoardSearchAndSortRow(
                        query = search,
                        onQueryChange = { search = it },
                        sortOrder = sortOrder,
                        onSortChange = { sortOrder = it },
                    )
                }
            }

            if (filteredRanking.isEmpty()) {
                item(key = "empty_ranked") {
                    GlassNote(
                        when {
                            search.trim().isNotEmpty() -> {
                                "No events match \"$search\" in $season."
                            }

                            effectiveFavoritesOnly -> {
                                "None of your saved tournaments has a reading for this filter in $season."
                            }

                            metric == Metric.SPEED && filteredTaRanking.isNotEmpty() -> {
                                "No CALC/LIVE readings for this filter. TA-only references are listed separately below."
                            }

                            else -> {
                                "No $season readings for this filter. Try another season or surface."
                            }
                        },
                    )
                }
            } else {
                items(
                    items = filteredRanking,
                    key = { row -> "ranked_${row.tournament.id}" },
                ) { row ->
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
                }
            }

            if (metric == Metric.SPEED && filteredTaRanking.isNotEmpty()) {
                item(key = "ta_header") {
                    Column {
                        Spacer(Modifier.height(10.dp))
                        SectionLabel(text = "TA-only references")
                        Spacer(Modifier.height(5.dp))
                        Text(
                            text =
                                "Published Tennis Abstract values are shown separately. They are not ranked against CALC " +
                                    "because the two source populations are normalised independently.",
                            style = TextStyle(fontSize = 11.sp, lineHeight = 15.sp),
                            color = colors.textFaint,
                        )
                    }
                }
                items(
                    items = filteredTaRanking,
                    key = { row -> "ta_${row.tournament.id}" },
                ) { row ->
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
                }
            }

            if (statusNote != null) {
                item(key = "status_note") {
                    Column {
                        Spacer(Modifier.height(4.dp))
                        GlassNote(statusNote)
                    }
                }
            }

            item(key = "source_line") {
                Column {
                    Spacer(Modifier.height(8.dp))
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
                }
            }
        }
    }
}

@Composable
private fun BoardSearchAndSortRow(
    query: String,
    onQueryChange: (String) -> Unit,
    sortOrder: BoardSortOrder,
    onSortChange: (BoardSortOrder) -> Unit,
) {
    val colors = PaceTheme.colors
    val fieldBg = Color.White.copy(alpha = if (colors.isDark) 0.06f else 0.72f)
    val fieldBorder = Color.White.copy(alpha = if (colors.isDark) 0.14f else 0.90f)
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(
            modifier =
                Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(14.dp))
                    .background(fieldBg, RoundedCornerShape(14.dp))
                    .border(1.dp, fieldBorder, RoundedCornerShape(14.dp))
                    .padding(horizontal = 12.dp, vertical = 9.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Box(Modifier.weight(1f)) {
                if (query.isEmpty()) {
                    Text(
                        text = "Filter tournaments by name, city or surface",
                        style = TextStyle(fontSize = 12.5.sp),
                        color = colors.textFaint,
                    )
                }
                BasicTextField(
                    value = query,
                    onValueChange = onQueryChange,
                    singleLine = true,
                    textStyle = TextStyle(fontSize = 13.sp, color = colors.text),
                    cursorBrush = SolidColor(colors.readableAccent()),
                    modifier =
                        Modifier
                            .fillMaxWidth()
                            .semantics { contentDescription = "Filter tournaments by name, city or surface" },
                )
            }
            if (query.isNotEmpty()) {
                Text(
                    text = "Clear",
                    style = TextStyle(fontSize = 11.sp, fontWeight = FontWeight.SemiBold),
                    color = colors.textDim,
                    modifier =
                        Modifier
                            .semantics { contentDescription = "Clear tournament filter" }
                            .clickable(role = Role.Button) { onQueryChange("") },
                )
            }
        }
        Row(
            modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            BoardSortOrder.entries.forEach { order ->
                GlassChip(
                    text = order.label,
                    selected = sortOrder == order,
                    onClick = { onSortChange(order) },
                    selectionRole = Role.RadioButton,
                )
            }
        }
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
