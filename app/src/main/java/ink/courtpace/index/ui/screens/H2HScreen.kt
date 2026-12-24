package ink.courtpace.index.ui.screens

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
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
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ink.courtpace.index.core.h2h.H2HAnalytics
import ink.courtpace.index.core.h2h.H2HComparison
import ink.courtpace.index.core.h2h.H2HMatch
import ink.courtpace.index.core.h2h.H2HPlayer
import ink.courtpace.index.core.h2h.H2HRepository
import ink.courtpace.index.core.h2h.H2HSurfaceFilter
import ink.courtpace.index.core.playerstats.PlayerStatsData
import ink.courtpace.index.core.playerstats.PlayerStatsLiveUpdater
import ink.courtpace.index.core.playerstats.PlayerStatsRepository
import ink.courtpace.index.ui.components.shareH2HCard
import ink.courtpace.index.ui.glass.GlassChip
import ink.courtpace.index.ui.glass.GlassNote
import ink.courtpace.index.ui.glass.GlassSurface
import ink.courtpace.index.ui.glass.LocalTabBarInset
import ink.courtpace.index.ui.glass.SectionLabel
import ink.courtpace.index.ui.theme.PaceTheme
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.time.LocalDate

private const val INITIAL_MEETINGS_LIMIT = 8
private const val STICKY_HEADER_SCROLL_THRESHOLD = 3

@Composable
fun H2HHost(
    initialPlayer: H2HPlayer? = null,
    onConsumeInitialPlayer: () -> Unit = {},
    canOpenMeeting: (H2HMatch) -> Boolean = { false },
    onOpenMeeting: ((H2HMatch) -> Unit)? = null,
    recentRivalries: List<Pair<H2HPlayer, H2HPlayer>> = emptyList(),
    onRivalryLoaded: ((H2HPlayer, H2HPlayer) -> Unit)? = null,
) {
    val context = LocalContext.current
    var asset by remember { mutableStateOf<PlayerStatsData?>(null) }
    var statsError by remember { mutableStateOf<String?>(null) }
    var loadingStats by remember { mutableStateOf(true) }
    val liveState by PlayerStatsLiveUpdater.state.collectAsState()

    LaunchedEffect(context) {
        try {
            val alreadyLoaded = PlayerStatsLiveUpdater.state.value?.data
            val initial =
                alreadyLoaded ?: withContext(Dispatchers.IO) {
                    PlayerStatsRepository.load(context)
                }
            asset = initial
            statsError = null
            PlayerStatsLiveUpdater.publishInitial(initial)
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (failure: Exception) {
            statsError = failure.message ?: "The Player Stats archive could not be read."
        } finally {
            loadingStats = false
        }
    }

    LaunchedEffect(liveState) {
        liveState?.let { state ->
            asset = state.data
            statsError = null
        }
    }

    if (loadingStats && asset == null) {
        val colors = PaceTheme.colors
        Column(
            modifier = Modifier.fillMaxSize().statusBarsPadding(),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.Center,
        ) {
            CircularProgressIndicator(color = colors.accent)
            Spacer(Modifier.height(12.dp))
            Text("Preparing player records…", color = colors.textDim)
        }
    } else {
        H2HScreen(
            asset = asset,
            playerStatsError = statsError,
            initialPlayer = initialPlayer,
            onConsumeInitialPlayer = onConsumeInitialPlayer,
            canOpenMeeting = canOpenMeeting,
            onOpenMeeting = onOpenMeeting,
            recentRivalries = recentRivalries,
            onRivalryLoaded = onRivalryLoaded,
        )
    }
}

@Composable
fun H2HScreen(
    asset: PlayerStatsData? = null,
    playerStatsError: String? = null,
    initialPlayer: H2HPlayer? = null,
    onConsumeInitialPlayer: () -> Unit = {},
    canOpenMeeting: (H2HMatch) -> Boolean = { false },
    onOpenMeeting: ((H2HMatch) -> Unit)? = null,
    recentRivalries: List<Pair<H2HPlayer, H2HPlayer>> = emptyList(),
    onRivalryLoaded: ((H2HPlayer, H2HPlayer) -> Unit)? = null,
) {
    val colors = PaceTheme.colors
    val context = LocalContext.current
    val tokens = h2hTokens(colors)
    val currentYear = asset?.meta?.lastSeason?.takeIf { it > 0 } ?: LocalDate.now().year
    val listState = rememberLazyListState()
    val scope = rememberCoroutineScope()

    var first by remember { mutableStateOf<H2HPlayer?>(null) }
    var second by remember { mutableStateOf<H2HPlayer?>(null) }
    var comparison by remember { mutableStateOf<H2HComparison?>(null) }
    var loading by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var recordTab by remember { mutableStateOf(H2HRecordTab.CAREER) }
    var recordSurface by remember { mutableStateOf(H2HSurfaceFilter.ALL) }
    var meetingFilter by remember { mutableStateOf(H2HMeetingFilter.ALL) }
    var newestFirst by remember { mutableStateOf(true) }
    var showAllMeetings by remember { mutableStateOf(false) }

    LaunchedEffect(initialPlayer?.id) {
        if (initialPlayer != null) {
            first = initialPlayer
            if (second?.id == initialPlayer.id) second = null
            onConsumeInitialPlayer()
        }
    }

    LaunchedEffect(first?.id, second?.id) {
        comparison = null
        error = null
        meetingFilter = H2HMeetingFilter.ALL
        showAllMeetings = false
        val playerA = first
        val playerB = second
        if (playerA == null || playerB == null || playerA.id == playerB.id) {
            loading = false
            return@LaunchedEffect
        }
        loading = true
        try {
            val loadedComparison = H2HRepository.loadComparison(playerA, playerB)
            comparison = loadedComparison
            onRivalryLoaded?.invoke(loadedComparison.player1.player, loadedComparison.player2.player)
            val venues = asset?.meta?.tournamentIndoorById.orEmpty()
            val ytdA =
                H2HAnalytics.record(
                    playerId = loadedComparison.player1.player.id,
                    playerStats = asset?.players?.firstOrNull { it.id == loadedComparison.player1.player.id },
                    matches = loadedComparison.player1.matches,
                    year = currentYear,
                    surface = H2HSurfaceFilter.ALL,
                    tournamentIndoorById = venues,
                )
            val ytdB =
                H2HAnalytics.record(
                    playerId = loadedComparison.player2.player.id,
                    playerStats = asset?.players?.firstOrNull { it.id == loadedComparison.player2.player.id },
                    matches = loadedComparison.player2.matches,
                    year = currentYear,
                    surface = H2HSurfaceFilter.ALL,
                    tournamentIndoorById = venues,
                )
            val hasYtdActivity = (ytdA.matches ?: 0) > 0 || (ytdB.matches ?: 0) > 0
            recordTab = if (hasYtdActivity) H2HRecordTab.YTD else H2HRecordTab.CAREER
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (failure: Exception) {
            error = failure.message ?: "Could not load the head-to-head data."
        } finally {
            loading = false
        }
    }

    val loaded = comparison
    val showStickyHeader by remember(loaded) {
        derivedStateOf {
            loaded != null && listState.firstVisibleItemIndex >= STICKY_HEADER_SCROLL_THRESHOLD
        }
    }

    val venues = asset?.meta?.tournamentIndoorById.orEmpty()
    val activeYear = if (recordTab == H2HRecordTab.YTD) currentYear else null

    val firstRecord =
        remember(loaded, asset, activeYear, recordSurface) {
            loaded?.let {
                H2HAnalytics.record(
                    playerId = it.player1.player.id,
                    playerStats = asset?.players?.firstOrNull { p -> p.id == it.player1.player.id },
                    matches = it.player1.matches,
                    year = activeYear,
                    surface = recordSurface,
                    tournamentIndoorById = venues,
                )
            }
        }
    val secondRecord =
        remember(loaded, asset, activeYear, recordSurface) {
            loaded?.let {
                H2HAnalytics.record(
                    playerId = it.player2.player.id,
                    playerStats = asset?.players?.firstOrNull { p -> p.id == it.player2.player.id },
                    matches = it.player2.matches,
                    year = activeYear,
                    surface = recordSurface,
                    tournamentIndoorById = venues,
                )
            }
        }
    val firstSetRecord =
        remember(loaded, activeYear, recordSurface, venues) {
            loaded?.let {
                H2HAnalytics.setRecord(
                    playerId = it.player1.player.id,
                    meetings = it.player1.matches,
                    year = activeYear,
                    surface = recordSurface,
                    tournamentIndoorById = venues,
                    eligibleTourMatchesOnly = true,
                )
            }
        }
    val secondSetRecord =
        remember(loaded, activeYear, recordSurface, venues) {
            loaded?.let {
                H2HAnalytics.setRecord(
                    playerId = it.player2.player.id,
                    meetings = it.player2.matches,
                    year = activeYear,
                    surface = recordSurface,
                    tournamentIndoorById = venues,
                    eligibleTourMatchesOnly = true,
                )
            }
        }

    val filteredMeetings =
        remember(loaded?.meetings, meetingFilter, newestFirst) {
            val base = loaded?.meetings.orEmpty().filter(meetingFilter::matches)
            if (newestFirst) base else base.reversed()
        }
    val visibleMeetings =
        remember(filteredMeetings, showAllMeetings) {
            if (showAllMeetings) filteredMeetings else filteredMeetings.take(INITIAL_MEETINGS_LIMIT)
        }
    // Keep the computed breakdown index aligned with the conditional records and warning items below.
    val hasFirstRecordSections = firstRecord != null && firstSetRecord != null
    val hasSecondRecordSections = secondRecord != null && secondSetRecord != null
    val hasRecordSections = hasFirstRecordSections && hasSecondRecordSections
    val warningItemCount =
        (if (loading) 1 else 0) +
            (if (playerStatsError != null) 1 else 0) +
            (if (asset == null && playerStatsError == null && loaded != null) 1 else 0) +
            (if (error != null) 1 else 0)
    val breakdownHeaderIndex = 4 + (if (hasRecordSections) 1 else 0) + warningItemCount

    Box(modifier = Modifier.fillMaxSize().statusBarsPadding()) {
        LazyColumn(
            state = listState,
            modifier = Modifier.fillMaxSize(),
            contentPadding =
                PaddingValues(
                    start = 20.dp,
                    top = 16.dp,
                    end = 20.dp,
                    bottom = LocalTabBarInset.current,
                ),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            item(key = "header") {
                Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    ScreenTitle("H2H") {
                        if (loaded != null) {
                            Text(
                                text = "Share",
                                style = TextStyle(fontSize = 11.5.sp, fontWeight = FontWeight.SemiBold),
                                color = colors.text,
                                modifier =
                                    Modifier
                                        .clip(CircleShape)
                                        .background(tokens.chipBg, CircleShape)
                                        .border(1.dp, tokens.chipBorder, CircleShape)
                                        .clickable(role = Role.Button, onClickLabel = "Share head-to-head card") {
                                            shareH2HCard(context = context, comparison = loaded)
                                        }.padding(horizontal = 12.dp, vertical = 6.dp),
                            )
                        }
                    }
                    Text(
                        "Compare rivalries, results and career records",
                        color = colors.textDim,
                        fontSize = 12.sp,
                    )
                }
            }

            item(key = "picker") {
                GlassSurface(
                    modifier = Modifier.fillMaxWidth(),
                    contentPadding = PaddingValues(16.dp),
                    elevation = 12.dp,
                ) {
                    SectionLabel("CHOOSE TWO PLAYERS")
                    Spacer(Modifier.height(10.dp))
                    H2HPlayerPickerPair(
                        first = first,
                        second = second,
                        onFirstSelected = { first = it },
                        onSecondSelected = { second = it },
                        onSwap = {
                            val currentFirst = first
                            first = second
                            second = currentFirst
                        },
                    )
                    if (recentRivalries.isNotEmpty()) {
                        Spacer(Modifier.height(12.dp))
                        SectionLabel("RECENT RIVALRIES")
                        Spacer(Modifier.height(6.dp))
                        Row(
                            modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            recentRivalries.forEach { (playerA, playerB) ->
                                val selected =
                                    (first?.id == playerA.id && second?.id == playerB.id) ||
                                        (first?.id == playerB.id && second?.id == playerA.id)
                                val labelA = playerA.name.substringAfterLast(' ')
                                val labelB = playerB.name.substringAfterLast(' ')
                                GlassChip(
                                    label = "$labelA vs $labelB",
                                    selected = selected,
                                    onClick = {
                                        first = playerA
                                        second = playerB
                                    },
                                )
                            }
                        }
                    }
                    if (first != null && second != null && first?.id == second?.id) {
                        Spacer(Modifier.height(10.dp))
                        GlassNote("Select two different players to compare their records.")
                    }
                }
            }

            if (first == null || second == null) {
                item(key = "empty_prompt") {
                    GlassNote("Search for two ATP players above. Their head-to-head history and player records will appear here.")
                }
            }

            if (loading) {
                item(key = "loading") {
                    Row(
                        modifier = Modifier.fillMaxWidth().padding(vertical = 28.dp),
                        horizontalArrangement = Arrangement.Center,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        CircularProgressIndicator(color = colors.accent)
                        Spacer(Modifier.width(12.dp))
                        Text("Loading player records and meetings…", color = colors.textDim)
                    }
                }
            }

            playerStatsError?.let { message ->
                item(key = "stats_error") {
                    GlassNote("Player W/L archive unavailable: $message. H2H meetings and player facts can still be shown.")
                }
            }
            if (asset == null && playerStatsError == null && loaded != null) {
                item(key = "stats_unavailable") {
                    GlassNote("Player W/L archive is unavailable for these selections; match-level H2H data remains available.")
                }
            }
            error?.let { message ->
                item(key = "h2h_error") {
                    GlassNote("H2H data could not be loaded: $message")
                }
            }

            if (loaded != null) {
                item(key = "hero") {
                    H2HScoreCard(
                        first = loaded.player1,
                        second = loaded.player2,
                        meetings = loaded.meetings,
                        onSurfaceClick = { surfaceFilter ->
                            meetingFilter = surfaceFilter
                            showAllMeetings = true
                            scope.launch {
                                listState.animateScrollToItem(breakdownHeaderIndex)
                            }
                        },
                    )
                }

                item(key = "profile") {
                    PlayerProfileCard(
                        first = loaded.player1,
                        second = loaded.player2,
                    )
                }

                if (hasRecordSections) {
                    item(key = "records") {
                        RecordSection(
                            currentYear = currentYear,
                            selectedTab = recordTab,
                            onTabSelected = { recordTab = it },
                            surface = recordSurface,
                            onSurface = { recordSurface = it },
                            firstRecord = firstRecord,
                            firstSetRecord = firstSetRecord,
                            secondRecord = secondRecord,
                            secondSetRecord = secondSetRecord,
                        )
                    }
                }

                item(key = "breakdown_header") {
                    val filteredFirstWins = H2HAnalytics.winsAgainst(loaded.player1.player.id, filteredMeetings)
                    val filteredSecondWins = H2HAnalytics.winsAgainst(loaded.player2.player.id, filteredMeetings)
                    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                                SectionLabel("H2H EVENT BREAKDOWN")
                                Text(
                                    text =
                                        "${filteredMeetings.size} meetings ($filteredFirstWins–$filteredSecondWins) · " +
                                            if (newestFirst) "newest first" else "oldest first",
                                    style = TextStyle(fontSize = 11.5.sp, fontFeatureSettings = "tnum"),
                                    color = colors.textDim,
                                )
                            }
                            Text(
                                text = if (newestFirst) "Newest ↓" else "Oldest ↑",
                                style = TextStyle(fontSize = 11.sp, fontWeight = FontWeight.SemiBold),
                                color = colors.textDim,
                                modifier =
                                    Modifier
                                        .clip(CircleShape)
                                        .background(tokens.chipBg, CircleShape)
                                        .border(1.dp, tokens.chipBorder, CircleShape)
                                        .clickable(role = Role.Button) { newestFirst = !newestFirst }
                                        .padding(horizontal = 10.dp, vertical = 6.dp),
                            )
                        }

                        Row(
                            modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                            horizontalArrangement = Arrangement.spacedBy(6.dp),
                        ) {
                            H2HMeetingFilter.entries.forEach { option ->
                                val count = loaded.meetings.count(option::matches)
                                GlassChip(
                                    text = "${option.label} · $count",
                                    selected = meetingFilter == option,
                                    onClick = {
                                        meetingFilter = option
                                        showAllMeetings = false
                                    },
                                    selectionRole = Role.RadioButton,
                                )
                            }
                        }
                    }
                }

                if (filteredMeetings.isEmpty()) {
                    item(key = "no_meetings") {
                        GlassNote(
                            if (loaded.meetings.isEmpty()) {
                                "No recorded ATP meetings were found for this pair."
                            } else {
                                "No meetings match the selected ${meetingFilter.label} filter."
                            },
                        )
                    }
                } else {
                    items(
                        items = visibleMeetings,
                        key = { "${it.id}_${it.date}_${it.eventName}_${it.round}" },
                    ) { match ->
                        H2HMeetingRow(
                            match = match,
                            firstPlayerId = loaded.player1.player.id,
                            onClick =
                                if (onOpenMeeting != null && canOpenMeeting(match)) {
                                    { onOpenMeeting(match) }
                                } else {
                                    null
                                },
                        )
                    }

                    if (filteredMeetings.size > INITIAL_MEETINGS_LIMIT) {
                        item(key = "show_more") {
                            Box(
                                modifier =
                                    Modifier
                                        .fillMaxWidth()
                                        .clip(RoundedCornerShape(16.dp))
                                        .background(tokens.chipBg, RoundedCornerShape(16.dp))
                                        .border(1.dp, tokens.chipBorder, RoundedCornerShape(16.dp))
                                        .clickable(role = Role.Button) { showAllMeetings = !showAllMeetings }
                                        .padding(vertical = 12.dp),
                                contentAlignment = Alignment.Center,
                            ) {
                                Text(
                                    text =
                                        if (showAllMeetings) {
                                            "Show fewer meetings"
                                        } else {
                                            "Show all ${filteredMeetings.size} meetings"
                                        },
                                    style = TextStyle(fontSize = 12.sp, fontWeight = FontWeight.SemiBold),
                                    color = colors.text,
                                )
                            }
                        }
                    }
                }

                item(key = "source") {
                    Text(
                        text =
                            "Match results, player profiles and rankings: TennisMyLife · " +
                                "retrieved ${H2HAnalytics.formatDate(loaded.fetchedAt)}",
                        style = TextStyle(fontSize = 10.5.sp, lineHeight = 15.sp),
                        color = colors.textFaint,
                    )
                }
            }
        }

        AnimatedVisibility(
            visible = showStickyHeader,
            enter = fadeIn() + slideInVertically { -it / 2 },
            exit = fadeOut() + slideOutVertically { -it / 2 },
            modifier =
                Modifier
                    .align(Alignment.TopCenter)
                    .padding(horizontal = 16.dp, vertical = 8.dp),
        ) {
            if (loaded != null) {
                val p1Wins = H2HAnalytics.winsAgainst(loaded.player1.player.id, loaded.meetings)
                val p2Wins = H2HAnalytics.winsAgainst(loaded.player2.player.id, loaded.meetings)
                StickyH2HBar(
                    firstName = shortLastName(loaded.player1.player.name),
                    secondName = shortLastName(loaded.player2.player.name),
                    firstWins = p1Wins,
                    secondWins = p2Wins,
                )
            }
        }
    }
}

@Composable
private fun StickyH2HBar(
    firstName: String,
    secondName: String,
    firstWins: Int,
    secondWins: Int,
) {
    val colors = PaceTheme.colors
    val tokens = h2hTokens(colors)
    GlassSurface(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(99.dp),
        scrim = colors.ink.copy(alpha = if (colors.isDark) 0.72f else 0.78f),
        contentPadding = PaddingValues(horizontal = 14.dp, vertical = 9.dp),
        elevation = 14.dp,
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp),
                modifier = Modifier.weight(1f),
            ) {
                Box(Modifier.size(7.dp).background(tokens.p1Bar, CircleShape))
                Text(
                    text = firstName,
                    style = TextStyle(fontSize = 12.sp, fontWeight = FontWeight.SemiBold),
                    color = colors.text,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(5.dp),
            ) {
                Text(
                    text = firstWins.toString(),
                    style = TextStyle(fontSize = 13.5.sp, fontWeight = FontWeight.ExtraBold, fontFeatureSettings = "tnum"),
                    color = tokens.p1Text,
                )
                Text(
                    text = "–",
                    style = TextStyle(fontSize = 12.sp),
                    color = colors.textFaint,
                )
                Text(
                    text = secondWins.toString(),
                    style = TextStyle(fontSize = 13.5.sp, fontWeight = FontWeight.ExtraBold, fontFeatureSettings = "tnum"),
                    color = tokens.p2Text,
                )
            }
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.End,
                modifier = Modifier.weight(1f),
            ) {
                Text(
                    text = secondName,
                    style = TextStyle(fontSize = 12.sp, fontWeight = FontWeight.SemiBold),
                    color = colors.text,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Spacer(Modifier.width(6.dp))
                Box(Modifier.size(7.dp).background(tokens.p2Bar, CircleShape))
            }
        }
    }
}

private fun shortLastName(fullName: String): String = fullName.trim().substringAfterLast(' ').ifBlank { fullName }
