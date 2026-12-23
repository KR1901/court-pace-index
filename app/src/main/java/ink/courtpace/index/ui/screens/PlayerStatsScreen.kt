package ink.courtpace.index.ui.screens

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Text
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ink.courtpace.index.core.playerstats.HeightGroupCohort
import ink.courtpace.index.core.playerstats.HeightGroupMatchScope
import ink.courtpace.index.core.playerstats.PlayerRankingMetric
import ink.courtpace.index.core.playerstats.PlayerStatsAnalytics
import ink.courtpace.index.core.playerstats.PlayerStatsData
import ink.courtpace.index.core.playerstats.PlayerStatsDateTime
import ink.courtpace.index.core.playerstats.PlayerStatsLiveUpdater
import ink.courtpace.index.core.playerstats.PlayerStatsPlayer
import ink.courtpace.index.core.playerstats.PlayerStatsRepository
import ink.courtpace.index.core.playerstats.PlayerSurfaceFilter
import ink.courtpace.index.ui.glass.GlassChip
import ink.courtpace.index.ui.glass.GlassNote
import ink.courtpace.index.ui.glass.GlassSurface
import ink.courtpace.index.ui.glass.HairLine
import ink.courtpace.index.ui.glass.LocalTabBarInset
import ink.courtpace.index.ui.theme.PaceTheme
import ink.courtpace.index.ui.theme.readableAccent
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.util.Locale

@Suppress("CyclomaticComplexMethod", "TooGenericExceptionCaught")
@Composable
fun PlayerStatsHost(onOpenH2H: ((PlayerStatsPlayer) -> Unit)? = null) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var asset by remember { mutableStateOf<PlayerStatsData?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var liveStatus by remember { mutableStateOf<String?>(null) }
    var providerStatus by remember { mutableStateOf<String?>(null) }
    var providerIsStale by remember { mutableStateOf(false) }
    var loading by remember { mutableStateOf(true) }
    var refreshing by remember { mutableStateOf(false) }
    val sharedLiveState by PlayerStatsLiveUpdater.state.collectAsState()

    LaunchedEffect(context) {
        loading = true
        error = null
        val initial =
            withContext(Dispatchers.IO) {
                runCatching { PlayerStatsRepository.load(context) }
            }
        initial
            .onSuccess {
                asset = it
                PlayerStatsLiveUpdater.publishInitial(it)
            }.onFailure { error = it.message ?: "Could not read the player statistics asset." }
        loading = false
    }

    LaunchedEffect(sharedLiveState) {
        sharedLiveState?.let { live ->
            asset = live.data
            liveStatus = live.checkedAt?.let {
                "Checked " + (PlayerStatsDateTime.formatTimestamp(it) ?: "time unavailable") +
                    " · +" + live.addedMatches + " results · " + live.enrichedMatches + " stats enriched"
            } ?: "Automatic sync scheduled"
            providerStatus = live.providerDataUpdatedAt?.let {
                "ATP/Davis Cup source files last changed " +
                    (PlayerStatsDateTime.formatTimestamp(it, includeSeconds = false) ?: "time unavailable")
            } ?: "ATP source timestamp unavailable"
            providerIsStale = live.providerDataIsStale
            error = live.error
        }
    }

    when {
        asset != null -> {
            PlayerStatsScreen(
                asset = asset!!,
                liveStatus = liveStatus,
                providerStatus = providerStatus,
                providerIsStale = providerIsStale,
                liveError = error,
                refreshing = refreshing,
                onRefresh = {
                    if (!refreshing) {
                        scope.launch {
                            refreshing = true
                            try {
                                PlayerStatsLiveUpdater.refresh(context)
                            } catch (cancelled: CancellationException) {
                                throw cancelled
                            } catch (failure: Exception) {
                                val message = failure.message ?: "Could not refresh player statistics."
                                error = message
                                PlayerStatsLiveUpdater.reportFailure(message)
                            } finally {
                                refreshing = false
                            }
                        }
                    }
                },
                onOpenH2H = onOpenH2H,
            )
        }

        loading -> {
            PlayerStatsLoading()
        }

        else -> {
            PlayerStatsError(message = error ?: "Player statistics are unavailable.")
        }
    }
}

@Suppress("CyclomaticComplexMethod")
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun PlayerStatsScreen(
    asset: PlayerStatsData,
    liveStatus: String? = null,
    providerStatus: String? = null,
    providerIsStale: Boolean = false,
    liveError: String? = null,
    refreshing: Boolean = false,
    onRefresh: (() -> Unit)? = null,
    onOpenH2H: ((PlayerStatsPlayer) -> Unit)? = null,
) {
    val colors = PaceTheme.colors
    val activeTint = colors.readableAccent()
    val chipBg = Color.White.copy(alpha = if (colors.isDark) 0.07f else 0.62f)
    val chipBorder = Color.White.copy(alpha = if (colors.isDark) 0.14f else 0.90f)
    val years =
        remember(asset) {
            asset.players
                .asSequence()
                .flatMap { (it.seasons + it.davisCupSeasons + it.heightGroupSeasons).asSequence() }
                .map { it.y }
                .distinct()
                .sortedDescending()
                .toList()
        }
    var year by remember(asset) {
        mutableIntStateOf(years.firstOrNull() ?: asset.meta.lastSeason)
    }
    var mode by remember { mutableStateOf(PlayerStatsMode.RANKINGS) }
    var metric by remember { mutableStateOf(PlayerRankingMetric.HOLD) }
    var heightCohort by remember { mutableStateOf(HeightGroupCohort.TOP_100) }
    var heightMatchScope by remember { mutableStateOf(HeightGroupMatchScope.ALL_ATP_LEVELS) }
    var surface by remember { mutableStateOf(PlayerSurfaceFilter.ALL) }
    var minimumGames by remember { mutableIntStateOf(100) }
    var search by remember { mutableStateOf("") }
    var heightSort by remember { mutableStateOf<PlayerRankingMetric?>(null) }
    var showSyncDetails by remember { mutableStateOf(false) }
    var showCohortDetails by remember { mutableStateOf(false) }
    var showMethodInfo by remember { mutableStateOf(false) }

    val rankingRows =
        remember(asset, year, surface, metric, minimumGames) {
            PlayerStatsAnalytics.rankings(asset, year, surface, metric, minimumGames)
        }
    val visibleRows =
        remember(rankingRows, search) {
            val query = search.trim().lowercase()
            if (query.isEmpty()) {
                rankingRows.filter { it.matches > 0 || it.score != null }
            } else {
                rankingRows.filter {
                    it.player.name
                        .lowercase()
                        .contains(query) ||
                        (
                            it.player.country
                                ?.lowercase()
                                ?.contains(query) == true
                        ) ||
                        it.player.id
                            .lowercase()
                            .contains(query)
                }
            }
        }
    val heightResult =
        remember(asset, year, surface, heightCohort, heightMatchScope) {
            PlayerStatsAnalytics.heightGroups(asset, year, surface, heightCohort, heightMatchScope)
        }
    val yearSnapshot =
        remember(asset, year) {
            asset.meta.top100SeasonSnapshots.firstOrNull { it.year == year }
        }
    val expandedYearSnapshot =
        remember(asset, year) {
            asset.meta.top1000SeasonSnapshots.firstOrNull { it.year == year }
        }
    val cohortLabel =
        if (year == asset.meta.lastSeason) {
            "live " + heightCohort.label + " players"
        } else {
            "year-end " + heightCohort.label + " players"
        }

    PullToRefreshBox(
        isRefreshing = refreshing,
        onRefresh = { onRefresh?.invoke() },
        modifier = Modifier.fillMaxSize().statusBarsPadding(),
    ) {
        LazyColumn(
            modifier = Modifier.fillMaxSize(),
            contentPadding =
                PaddingValues(
                    start = 20.dp,
                    top = 16.dp,
                    end = 20.dp,
                    bottom = LocalTabBarInset.current,
                ),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            item {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Text(
                            text = "Players",
                            modifier = Modifier.weight(1f),
                            style = TextStyle(fontSize = 28.sp, lineHeight = 32.sp, fontWeight = FontWeight.Bold),
                            color = colors.text,
                        )
                        Box(
                            modifier =
                                Modifier
                                    .size(30.dp)
                                    .clip(CircleShape)
                                    .background(if (showMethodInfo) colors.accentSoft else chipBg, CircleShape)
                                    .border(1.dp, if (showMethodInfo) activeTint else chipBorder, CircleShape)
                                    .clickable(role = Role.Button) { showMethodInfo = !showMethodInfo },
                            contentAlignment = Alignment.Center,
                        ) {
                            Text(
                                text = "i",
                                style = TextStyle(fontSize = 12.sp, fontWeight = FontWeight.Bold),
                                color = if (showMethodInfo) activeTint else colors.textDim,
                            )
                        }
                        FilterMenu(label = year.toString(), options = years, optionLabel = { it.toString() }) { year = it }
                    }

                    AnimatedVisibility(visible = showMethodInfo) {
                        GlassNote(
                            text =
                                if (mode == PlayerStatsMode.RANKINGS) {
                                    "Rankings cover ATP Tour and Davis Cup singles. Qualified players receive ranks; " +
                                        "those below $minimumGames relevant games stay visible, unranked. " +
                                        "Combined is H+B: Hold% plus Break%."
                                } else if (heightMatchScope == HeightGroupMatchScope.ALL_ATP_LEVELS) {
                                    "Groups under 10 players are small samples. Group percentages are pooled from all eligible games, " +
                                        "including ATP Tour main-draw, Challenger main-draw, and Tour qualifying singles. " +
                                        "Missing values are not imputed."
                                } else {
                                    "Groups under 10 players are small samples. Group percentages are pooled from all eligible games " +
                                        "in completed ATP Tour main-draw singles matches only. Missing values are not imputed."
                                },
                        )
                    }

                    // Sync state only describes the live season, so archive years do not show it.
                    if (year == asset.meta.lastSeason) {
                        val summary =
                            when {
                                liveError != null -> "Sync issue · saved statistics shown"
                                providerIsStale -> "Source not updated recently"
                                else -> liveStatus ?: "Preparing automatic updates"
                            }
                        Text(
                            text = summary + if (showSyncDetails) " ▴" else " ▾",
                            modifier =
                                Modifier
                                    .fillMaxWidth()
                                    .clickable(role = Role.Button) { showSyncDetails = !showSyncDetails }
                                    .padding(vertical = 4.dp),
                            style = TextStyle(fontSize = 11.sp, fontFeatureSettings = "tnum"),
                            color = colors.textDim,
                        )
                        if (showSyncDetails) {
                            val lastUpdated =
                                asset.meta.liveUpdatedAt
                                    ?.let { PlayerStatsDateTime.formatTimestamp(it, includeSeconds = false) }
                                    ?.let { " · last updated " + it }
                                    .orEmpty()
                            GlassNote(
                                text =
                                    listOfNotNull(
                                        "Archive " + (PlayerStatsDateTime.formatDate(asset.meta.generated) ?: "—"),
                                        liveStatus,
                                        providerStatus,
                                        asset.meta.liveMatchCount.toString() + " new results, " +
                                            asset.meta.liveEnrichedMatchCount + " stat enrichments since archive" + lastUpdated,
                                        liveError?.let { "Live sync issue: " + it + ". The app will retry automatically." },
                                    ).joinToString("\n"),
                            )
                        }
                    }

                    PlayerModeSegmentedControl(
                        selected = mode,
                        onSelect = { mode = it },
                    )

                    Row(
                        modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                        horizontalArrangement = Arrangement.spacedBy(7.dp),
                    ) {
                        if (mode == PlayerStatsMode.HEIGHT_GROUPS) {
                            FilterMenu(
                                label = heightCohort.label,
                                options = HeightGroupCohort.entries,
                                optionLabel = { it.label },
                            ) { heightCohort = it }
                            FilterMenu(
                                label = heightMatchScope.label,
                                options = HeightGroupMatchScope.entries,
                                optionLabel = { it.label },
                            ) { heightMatchScope = it }
                        }
                        FilterMenu(
                            label = surface.label,
                            options = PlayerSurfaceFilter.entries,
                            optionLabel = { it.label },
                        ) { surface = it }
                        if (mode == PlayerStatsMode.RANKINGS) {
                            FilterMenu(
                                label = sampleLabel(minimumGames),
                                options = listOf(0, 50, 100, 250),
                                optionLabel = { sampleLabel(it) },
                            ) { minimumGames = it }
                        }
                    }
                }
            }

            val availableSeasons =
                when (mode) {
                    PlayerStatsMode.RANKINGS -> {
                        asset.meta.statsAvailableSeasons
                    }

                    PlayerStatsMode.HEIGHT_GROUPS -> {
                        if (heightMatchScope == HeightGroupMatchScope.ALL_ATP_LEVELS) {
                            asset.meta.heightGroupStatsAvailableSeasons.ifEmpty { asset.meta.statsAvailableSeasons }
                        } else {
                            asset.meta.atpTourStatsAvailableSeasons.ifEmpty { asset.meta.statsAvailableSeasons }
                        }
                    }
                }
            if (year !in availableSeasons) {
                item {
                    GlassNote(
                        text =
                            "No eligible service/return match-stat rows are available for " + year +
                                ". Match results may still be present, but Hold% and Break% cannot be calculated for this season.",
                    )
                }
            }

            if (mode == PlayerStatsMode.RANKINGS) {
                item {
                    GlassSearchField(
                        value = search,
                        onValueChange = { search = it },
                        placeholder = "Search player name, country or ID…",
                    )
                }

                item {
                    val ranked = visibleRows.count { it.rank != null }
                    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                        Text(
                            text =
                                if (search.isBlank()) {
                                    ranked.toString() + " ranked · " + (visibleRows.size - ranked) + " unranked · tap a row for details"
                                } else {
                                    visibleRows.size.toString() + " matching players · search covers the full archive"
                                },
                            style = TextStyle(fontSize = 11.5.sp, fontFeatureSettings = "tnum"),
                            color = colors.textDim,
                        )
                        StatsHeader(first = "Player", selected = metric) { metric = it }
                    }
                }

                if (visibleRows.isEmpty()) {
                    item {
                        EmptyPlayerStats(
                            text =
                                if (search.isBlank()) {
                                    "No eligible player rows for this year and surface."
                                } else {
                                    "No players match this search."
                                },
                        )
                    }
                } else {
                    items(visibleRows, key = { it.player.id }) { row ->
                        PlayerRankingItem(row = row, metric = metric, onOpenH2H = onOpenH2H)
                    }
                }
            } else {
                val byHeight = heightResult.groups.sortedBy { it.minCm ?: 0 }
                val shownGroups =
                    when (heightSort) {
                        null -> byHeight
                        PlayerRankingMetric.HOLD -> byHeight.sortedByDescending { it.holdPct ?: -1.0 }
                        PlayerRankingMetric.BREAK -> byHeight.sortedByDescending { it.breakPct ?: -1.0 }
                        PlayerRankingMetric.COMBINED -> byHeight.sortedByDescending { it.combined ?: -1.0 }
                    }
                val snapshotDateValue = expandedYearSnapshot?.asOf ?: yearSnapshot?.asOf
                val snapshotDate =
                    snapshotDateValue?.let {
                        PlayerStatsDateTime.formatDate(it) ?: it
                    }
                val snapshotProvider =
                    if (heightCohort == HeightGroupCohort.TOP_100) {
                        "TML"
                    } else {
                        expandedYearSnapshot?.provider ?: "TML"
                    }
                val unresolvedNote =
                    heightResult.unresolvedRankRows
                        .takeIf { it > 0 }
                        ?.let { count ->
                            " " + count +
                                " ranking row(s) in the selected cohort could not be matched to a stable ATP/TML " +
                                "player ID and are excluded from player-level height calculations."
                        }.orEmpty()
                val unresolvedExamples =
                    heightResult.unresolvedDetails.take(5).joinToString(" · ") { row ->
                        "#" + row.rank + " " + row.name + (row.country.takeIf { it.isNotBlank() }?.let { " (" + it + ")" } ?: "")
                    }
                val unresolvedAuditNote =
                    unresolvedExamples
                        .takeIf { it.isNotBlank() }
                        ?.let {
                            "Unresolved examples: " + it +
                                (heightResult.unresolvedRankRows - heightResult.unresolvedDetails.size)
                                    .takeIf { n -> n > 0 }
                                    ?.let { more ->
                                        " · " +
                                            more +
                                            " other rows"
                                    }.orEmpty()
                        }.orEmpty()
                val coverageNote =
                    if (heightResult.availableThroughRank > 0) {
                        " The dated ranking snapshot includes published positions through #" +
                            heightResult.availableThroughRank + "."
                    } else {
                        ""
                    }
                item {
                    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                        Text(
                            text =
                                year.toString() + " · " + cohortLabel + " · " + heightResult.cohortSize + " identified" +
                                    (heightResult.unresolvedRankRows.takeIf { it > 0 }?.let { " · " + it + " unresolved" } ?: "") +
                                    if (showCohortDetails) " ▴" else " ▾",
                            modifier =
                                Modifier
                                    .fillMaxWidth()
                                    .clickable(role = Role.Button) { showCohortDetails = !showCohortDetails }
                                    .padding(vertical = 6.dp),
                            style = TextStyle(fontSize = 11.5.sp, fontFeatureSettings = "tnum"),
                            color = colors.textDim,
                        )
                        Text(
                            text =
                                heightResult.heightKnown.toString() + " heights known · " +
                                    heightResult.unassignedHeight + " unassigned",
                            style = TextStyle(fontSize = 11.5.sp, fontFeatureSettings = "tnum"),
                            color = colors.textDim,
                        )
                    }
                }
                if (!heightResult.cohortAvailable) {
                    item {
                        GlassNote(
                            text =
                                if (
                                    heightResult.availableThroughRank == 0 &&
                                    yearSnapshot == null &&
                                    expandedYearSnapshot == null
                                ) {
                                    "No dated ATP ranking snapshot is available for " + year +
                                        ". The selected " + heightCohort.label + " cohort cannot be displayed."
                                } else {
                                    "Incomplete cohort: the " + snapshotProvider + " snapshot for " + year +
                                        " reaches only rank #" + heightResult.availableThroughRank + ". The complete " +
                                        heightCohort.label + " cohort is unavailable; no smaller cohort is substituted."
                                },
                        )
                    }
                }
                if (showCohortDetails) {
                    item {
                        GlassSurface(
                            modifier = Modifier.fillMaxWidth(),
                            shape = RoundedCornerShape(22.dp),
                            contentPadding = PaddingValues(14.dp),
                        ) {
                            Text(
                                text =
                                    if (year == asset.meta.lastSeason) {
                                        "Current ATP " + heightCohort.label + " · " + snapshotProvider
                                    } else {
                                        year.toString() + " ATP year-end " + heightCohort.label + " · " + snapshotProvider
                                    },
                                style = TextStyle(fontSize = 15.sp, fontWeight = FontWeight.SemiBold),
                                color = colors.text,
                            )
                            val snapshotDescription =
                                when {
                                    year == asset.meta.lastSeason && heightCohort != HeightGroupCohort.TOP_100 -> {
                                        "TML Top-100 cross-check · " + (snapshotDate ?: "date unavailable")
                                    }

                                    snapshotDate != null -> {
                                        snapshotProvider + " ranking snapshot · " + snapshotDate
                                    }

                                    else -> {
                                        "No ATP ranking snapshot available for " + year
                                    }
                                }
                            val identityResolutionNote =
                                expandedYearSnapshot
                                    ?.identityOverridesApplied
                                    ?.takeIf { it > 0 }
                                    ?.let { " · " + it + " official ATP profile IDs matched" }
                                    .orEmpty()
                            Text(
                                text =
                                    snapshotDescription + identityResolutionNote +
                                        " · " + heightResult.cohortSize + " identified players" +
                                        (
                                            heightResult.unresolvedRankRows
                                                .takeIf { it > 0 }
                                                ?.let { " · " + it + " unresolved" } ?: ""
                                        ),
                                style = TextStyle(fontSize = 11.5.sp),
                                color = colors.textDim,
                            )
                            HairLine()
                            GlassNote(
                                text =
                                    when {
                                        !heightResult.cohortAvailable -> {
                                            if (
                                                heightResult.availableThroughRank == 0 &&
                                                yearSnapshot == null &&
                                                expandedYearSnapshot == null
                                            ) {
                                                "No dated ATP ranking snapshot is available for " + year +
                                                    ". No cohort is substituted." + coverageNote
                                            } else {
                                                "The " + snapshotProvider + " snapshot for " + year + " only covers ranks through #" +
                                                    heightResult.availableThroughRank + "; a complete " + heightCohort.label +
                                                    " cohort is not available. No smaller cohort is substituted." +
                                                    coverageNote
                                            }
                                        }

                                        yearSnapshot == null && expandedYearSnapshot == null -> {
                                            "No dated ATP ranking snapshot is available for " + year + ". No cohort is substituted."
                                        }

                                        year == asset.meta.lastSeason -> {
                                            "The live season uses the latest available official ATP " + heightCohort.label +
                                                " ranking list for " + year + " from " + snapshotProvider +
                                                ". Group performance uses match statistics from " + year + "."
                                        }

                                        else -> {
                                            "The cohort is the " + heightCohort.label +
                                                " from the final ATP ranking snapshot published in " + year + " (" +
                                                (snapshotDate ?: snapshotDateValue.orEmpty()) +
                                                ") using " + snapshotProvider +
                                                ". Group performance uses match statistics from that same calendar year."
                                        }
                                    } + unresolvedNote,
                            )
                            if (unresolvedAuditNote.isNotBlank()) {
                                GlassNote(text = unresolvedAuditNote)
                            }
                        }
                    }
                }

                if (heightResult.cohortAvailable) {
                    item {
                        StatsHeader(
                            first =
                                when (heightSort) {
                                    null -> "Height (shortest first)"
                                    PlayerRankingMetric.HOLD -> "Height (Hold ↓)"
                                    PlayerRankingMetric.BREAK -> "Height (Break ↓)"
                                    PlayerRankingMetric.COMBINED -> "Height (H+B ↓)"
                                },
                            selected = heightSort,
                        ) {
                            // A second tap on the active column returns to height order.
                            heightSort = if (heightSort == it) null else it
                        }
                    }
                    items(shownGroups, key = { it.id }) { group ->
                        HeightGroupRow(group = group, selected = heightSort)
                    }
                } else {
                    item {
                        EmptyPlayerStats(
                            text =
                                "The selected " + heightCohort.label + " cohort is not present in this year's ranking snapshot. " +
                                    "Choose a smaller cohort or another year with sufficient ranking coverage.",
                        )
                    }
                }
            }

            item {
                Spacer(Modifier.height(6.dp))
                Text(
                    text = "SOURCE · " + asset.meta.source + " · PERSONAL NON-COMMERCIAL RESEARCH",
                    style = TextStyle(fontSize = 9.5.sp, fontWeight = FontWeight.SemiBold, letterSpacing = 0.8.sp),
                    color = colors.textFaint,
                )
                Text(
                    text =
                        "Calendar years · automatic foreground checks about every 15 seconds · " +
                            "Android background checks at 15-minute intervals or later · source publication may lag",
                    style = TextStyle(fontSize = 10.5.sp),
                    color = colors.textFaint,
                )
            }
        }
    }
}

private enum class PlayerStatsMode { RANKINGS, HEIGHT_GROUPS }

@Composable
private fun PlayerModeSegmentedControl(
    selected: PlayerStatsMode,
    onSelect: (PlayerStatsMode) -> Unit,
) {
    val colors = PaceTheme.colors
    val chipBg = Color.White.copy(alpha = if (colors.isDark) 0.07f else 0.62f)
    val chipBorder = Color.White.copy(alpha = if (colors.isDark) 0.14f else 0.90f)
    val options =
        listOf(
            PlayerStatsMode.RANKINGS to "Rankings",
            PlayerStatsMode.HEIGHT_GROUPS to "Height groups",
        )
    Row(
        modifier =
            Modifier
                .fillMaxWidth()
                .clip(CircleShape)
                .background(chipBg, CircleShape)
                .border(1.dp, chipBorder, CircleShape)
                .padding(3.dp)
                .selectableGroup(),
        horizontalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        options.forEach { (mode, label) ->
            val active = mode == selected
            val fill by animateColorAsState(
                targetValue = if (active) colors.accentSoft else Color.Transparent,
                animationSpec = tween(200),
                label = "playerModeFill",
            )
            Box(
                modifier =
                    Modifier
                        .weight(1f)
                        .clip(CircleShape)
                        .background(fill, CircleShape)
                        .selectable(
                            selected = active,
                            role = Role.RadioButton,
                            onClick = { onSelect(mode) },
                        ).padding(vertical = 9.dp),
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    text = label,
                    style = TextStyle(fontSize = 12.5.sp, fontWeight = if (active) FontWeight.SemiBold else FontWeight.Medium),
                    color = if (active) colors.text else colors.textDim,
                )
            }
        }
    }
}

@Composable
private fun GlassSearchField(
    value: String,
    onValueChange: (String) -> Unit,
    placeholder: String,
) {
    val colors = PaceTheme.colors
    val shape = RoundedCornerShape(16.dp)
    val bg = Color.White.copy(alpha = if (colors.isDark) 0.07f else 0.68f)
    val border = Color.White.copy(alpha = if (colors.isDark) 0.14f else 0.90f)
    Row(
        modifier =
            Modifier
                .fillMaxWidth()
                .clip(shape)
                .background(bg, shape)
                .border(1.dp, border, shape)
                .padding(horizontal = 14.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Box(modifier = Modifier.weight(1f)) {
            if (value.isEmpty()) {
                Text(
                    text = placeholder,
                    style = TextStyle(fontSize = 13.sp),
                    color = colors.textFaint,
                )
            }
            BasicTextField(
                value = value,
                onValueChange = onValueChange,
                singleLine = true,
                textStyle = TextStyle(fontSize = 13.5.sp, color = colors.text),
                cursorBrush = SolidColor(colors.readableAccent()),
                modifier =
                    Modifier
                        .fillMaxWidth()
                        .semantics {
                            contentDescription = "Search players by name, country or ID"
                        },
            )
        }
        if (value.isNotEmpty()) {
            Text(
                text = "Clear",
                style = TextStyle(fontSize = 11.5.sp, fontWeight = FontWeight.SemiBold),
                color = colors.textDim,
                modifier =
                    Modifier
                        .semantics { contentDescription = "Clear player search" }
                        .clickable(role = Role.Button) { onValueChange("") },
            )
        }
    }
}

private fun sampleLabel(games: Int): String = if (games == 0) "No minimum" else games.toString() + "+ games"

@Composable
private fun <T> FilterMenu(
    label: String,
    options: List<T>,
    optionLabel: (T) -> String,
    onSelect: (T) -> Unit,
) {
    var open by remember { mutableStateOf(false) }
    Box {
        GlassChip(text = label + " ▾", selected = false, onClick = { open = true }, selectionRole = Role.Button)
        DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
            options.forEach { option ->
                DropdownMenuItem(
                    text = { Text(optionLabel(option)) },
                    onClick = {
                        onSelect(option)
                        open = false
                    },
                )
            }
        }
    }
}

internal fun formatNumber(value: Double): String = String.format(Locale.US, "%.1f", value)
