package ink.courtpace.index.ui

import android.app.Activity
import android.content.Context
import android.view.accessibility.AccessibilityManager
import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.animation.core.snap
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.WindowInsetsSides
import androidx.compose.foundation.layout.asPaddingValues
import androidx.compose.foundation.layout.displayCutout
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.only
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.input.nestedscroll.NestedScrollConnection
import androidx.compose.ui.input.nestedscroll.NestedScrollSource
import androidx.compose.ui.input.nestedscroll.nestedScroll
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.view.WindowCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import ink.courtpace.index.core.analytics.PaceAnalytics
import ink.courtpace.index.core.h2h.H2HPlayer
import ink.courtpace.index.ui.glass.GlassTabBar
import ink.courtpace.index.ui.glass.Glyph
import ink.courtpace.index.ui.glass.LocalTabBarInset
import ink.courtpace.index.ui.glass.MeshBackground
import ink.courtpace.index.ui.glass.TabBarBehaviour
import ink.courtpace.index.ui.glass.rememberReduceMotion
import ink.courtpace.index.ui.screens.BoardScreen
import ink.courtpace.index.ui.screens.CompareScreen
import ink.courtpace.index.ui.screens.H2HHost
import ink.courtpace.index.ui.screens.MethodScreen
import ink.courtpace.index.ui.screens.PlayerStatsHost
import ink.courtpace.index.ui.screens.SurfacesScreen
import ink.courtpace.index.ui.screens.TournamentScreen
import ink.courtpace.index.ui.theme.CourtPaceTheme
import ink.courtpace.index.ui.theme.DefaultAccent
import ink.courtpace.index.ui.theme.PaceTheme

sealed interface Route {
    data class Tab(
        val index: Int,
    ) : Route

    data class Detail(
        val tournamentId: String,
        val season: Int,
    ) : Route

    data object Method : Route
}

private val WIDE_PANE_BREAKPOINT = 600.dp
private const val BOARD_PANE_WEIGHT = 0.46f
private const val DETAIL_PANE_WEIGHT = 0.54f

private val tabs =
    listOf(
        Glyph.GAUGE to "Pace",
        Glyph.LIBRARY to "Compare",
        Glyph.HOME to "Surfaces",
        Glyph.PLAYERS to "Players",
        Glyph.H2H to "H2H",
    )

@Composable
fun CourtPaceRoot(vm: AppViewModel = viewModel()) {
    val dataState by vm.data.collectAsStateWithLifecycle()
    val error by vm.error.collectAsStateWithLifecycle()
    val accent = DefaultAccent

    val systemDark = isSystemInDarkTheme()
    val dark =
        when (vm.themeMode) {
            ThemeMode.SYSTEM -> systemDark
            ThemeMode.LIGHT -> false
            ThemeMode.DARK -> true
        }
    CourtPaceTheme(dark = dark, accent = accent) {
        val colors = PaceTheme.colors
        val view = LocalView.current
        if (!view.isInEditMode) {
            SideEffect {
                val window = (view.context as? Activity)?.window ?: return@SideEffect
                WindowCompat.getInsetsController(window, view).apply {
                    isAppearanceLightStatusBars = !dark
                    isAppearanceLightNavigationBars = !dark
                }
            }
        }
        val route = vm.route

        BackHandler(enabled = vm.stack.isNotEmpty()) { vm.popRoute() }

        // The refresh result is a transient note, not a permanent banner.
        val refreshState = vm.refreshState
        LaunchedEffect(refreshState) {
            if (refreshState is RefreshState.Done || refreshState is RefreshState.Failed) {
                kotlinx.coroutines.delay(6_000)
                vm.clearRefreshState()
            }
        }

        val context = LocalContext.current
        val reduceMotion = rememberReduceMotion()

        // The bar steps out of the way on the way down and comes back on the way up. Keep
        // touch-exploration state live: TalkBack can be enabled or disabled without restarting
        // the Activity, and navigation must become visible immediately when it is enabled.
        var barHidden by remember { mutableStateOf(false) }
        var touchExploration by remember(context) {
            mutableStateOf(context.isTouchExplorationActive())
        }
        DisposableEffect(context) {
            val manager = context.getSystemService(Context.ACCESSIBILITY_SERVICE) as? AccessibilityManager
            val listener =
                AccessibilityManager.TouchExplorationStateChangeListener { enabled ->
                    touchExploration = enabled
                    if (enabled) barHidden = false
                }
            manager?.addTouchExplorationStateChangeListener(listener)
            onDispose {
                manager?.removeTouchExplorationStateChangeListener(listener)
            }
        }
        val density = LocalDensity.current
        val threshold = with(density) { 12.dp.toPx() }
        val connection =
            remember(touchExploration, threshold) {
                object : NestedScrollConnection {
                    override fun onPreScroll(
                        available: Offset,
                        source: NestedScrollSource,
                    ): Offset {
                        TabBarBehaviour
                            .next(available.y, threshold, touchExploration)
                            ?.let { barHidden = it }
                        return Offset.Zero
                    }
                }
            }

        LaunchedEffect(route) { barHidden = false }

        var barHeight by remember { mutableStateOf(76.dp) }
        val navInset = WindowInsets.safeDrawing.asPaddingValues().calculateBottomPadding()
        val hideOffset by animateDpAsState(
            targetValue = if (barHidden) barHeight + 28.dp else 0.dp,
            animationSpec = if (reduceMotion) snap() else tween(220),
            label = "barSlide",
        )

        Box(Modifier.fillMaxSize().background(colors.ink)) {
            MeshBackground(accent = accent)

            val data = dataState
            if (data == null) {
                LoadingState(message = error)
            } else {
                CompositionLocalProvider(
                    LocalTabBarInset provides (barHeight + 20.dp + navInset),
                ) {
                    AnimatedContent(
                        targetState = route,
                        transitionSpec = {
                            (fadeIn(tween(220)) + slideInVertically { it / 30 }) togetherWith
                                (fadeOut(tween(140)) + slideOutVertically { -it / 60 })
                        },
                        modifier =
                            Modifier
                                .fillMaxSize()
                                .nestedScroll(connection)
                                // shortEdges lets content run into a display cutout; in landscape
                                // that is the camera, so inset horizontally and nowhere else.
                                .windowInsetsPadding(
                                    WindowInsets.displayCutout.only(WindowInsetsSides.Horizontal),
                                ),
                        label = "route",
                    ) { current ->
                        when (current) {
                            is Route.Tab -> {
                                when (current.index) {
                                    0 -> {
                                        var wideDetail by remember { mutableStateOf<Pair<String, Int>?>(null) }
                                        BoxWithConstraints(Modifier.fillMaxSize()) {
                                            val isWide = maxWidth >= WIDE_PANE_BREAKPOINT
                                            if (isWide) {
                                                val defaultTournament =
                                                    PaceAnalytics.ranking(data, vm.season, vm.metric, vm.surfaces).firstOrNull()?.tournament
                                                        ?: data.tournaments.firstOrNull()
                                                val activeDetail =
                                                    wideDetail?.let { (id, s) ->
                                                        data.tournament(id, s)?.let { it to s }
                                                    } ?: defaultTournament?.let { t ->
                                                        val s =
                                                            if (data.isLive(t.id)) {
                                                                vm.season
                                                            } else {
                                                                data.detailSeason(t.id, vm.season)
                                                            }
                                                        t to s
                                                    }
                                                Row(Modifier.fillMaxSize()) {
                                                    Box(Modifier.weight(BOARD_PANE_WEIGHT).fillMaxHeight()) {
                                                        BoardScreen(
                                                            data = data,
                                                            season = vm.season,
                                                            metric = vm.metric,
                                                            surfaces = vm.surfaces,
                                                            seasons = vm.seasonsFor(data, vm.metric),
                                                            onSeason = { vm.selectSeason(it) },
                                                            onMetric = { vm.selectMetric(it) },
                                                            onSurface = { vm.toggleSurface(it) },
                                                            onOpen = { tournament ->
                                                                val detailSeason =
                                                                    if (data.isLive(tournament.id)) {
                                                                        vm.season
                                                                    } else {
                                                                        data.detailSeason(tournament.id, vm.season)
                                                                    }
                                                                wideDetail = tournament.id to detailSeason
                                                            },
                                                            refreshing = vm.refreshState is RefreshState.Running,
                                                            onRefresh = { vm.refresh() },
                                                            liveAceByEvent = vm.liveAceByEvent,
                                                            liveProgressByEvent = vm.liveProgressByEvent,
                                                            statusNote =
                                                                when (val state = vm.refreshState) {
                                                                    is RefreshState.Done -> state.message
                                                                    is RefreshState.Failed -> state.message
                                                                    else -> null
                                                                },
                                                            themeMode = vm.themeMode,
                                                            onCycleTheme = { vm.cycleThemeMode() },
                                                            onOpenMethod = { vm.pushRoute(Route.Method) },
                                                            lastRefreshedAt = vm.lastRefreshedAt,
                                                            favoriteIds = vm.favoriteTournamentIds,
                                                        )
                                                    }
                                                    Box(Modifier.width(1.dp).fillMaxHeight().background(colors.hairline))
                                                    Box(Modifier.weight(DETAIL_PANE_WEIGHT).fillMaxHeight()) {
                                                        activeDetail?.let { (tournament, detailSeason) ->
                                                            TournamentScreen(
                                                                data = data,
                                                                tournament = tournament,
                                                                season = detailSeason,
                                                                liveAceRating =
                                                                    vm.liveAceByEvent[tournament.id].takeIf {
                                                                        detailSeason == data.latestSeason
                                                                    },
                                                                onSelectSeason = { selected ->
                                                                    wideDetail = tournament.id to selected
                                                                },
                                                                onBack = { wideDetail = null },
                                                                showBackButton = false,
                                                                isComparing = vm.isComparing(tournament.id),
                                                                onToggleCompare = { vm.toggleCompare(tournament.id) },
                                                                isFavorite = vm.isFavoriteTournament(tournament.id),
                                                                onToggleFavorite = { vm.toggleFavoriteTournament(tournament.id) },
                                                            )
                                                        }
                                                    }
                                                }
                                            } else {
                                                BoardScreen(
                                                    data = data,
                                                    season = vm.season,
                                                    metric = vm.metric,
                                                    surfaces = vm.surfaces,
                                                    seasons = vm.seasonsFor(data, vm.metric),
                                                    onSeason = { vm.selectSeason(it) },
                                                    onMetric = { vm.selectMetric(it) },
                                                    onSurface = { vm.toggleSurface(it) },
                                                    onOpen = { tournament ->
                                                        val detailSeason =
                                                            if (data.isLive(tournament.id)) {
                                                                vm.season
                                                            } else {
                                                                data.detailSeason(tournament.id, vm.season)
                                                            }
                                                        vm.pushRoute(Route.Detail(tournament.id, detailSeason))
                                                    },
                                                    refreshing = vm.refreshState is RefreshState.Running,
                                                    onRefresh = { vm.refresh() },
                                                    liveAceByEvent = vm.liveAceByEvent,
                                                    liveProgressByEvent = vm.liveProgressByEvent,
                                                    statusNote =
                                                        when (val state = vm.refreshState) {
                                                            is RefreshState.Done -> state.message
                                                            is RefreshState.Failed -> state.message
                                                            else -> null
                                                        },
                                                    themeMode = vm.themeMode,
                                                    onCycleTheme = { vm.cycleThemeMode() },
                                                    onOpenMethod = { vm.pushRoute(Route.Method) },
                                                    lastRefreshedAt = vm.lastRefreshedAt,
                                                    favoriteIds = vm.favoriteTournamentIds,
                                                )
                                            }
                                        }
                                    }

                                    1 -> {
                                        CompareScreen(
                                            data = data,
                                            season = vm.season,
                                            selected = vm.compareIds,
                                            onToggle = { vm.toggleCompare(it) },
                                            onOpen = { tournament, selectedSeason ->
                                                // Compare owns its own year selector; details must open
                                                // the exact edition the user tapped, not the Pace tab's year.
                                                vm.pushRoute(Route.Detail(tournament.id, selectedSeason))
                                            },
                                        )
                                    }

                                    2 -> {
                                        SurfacesScreen(
                                            data = data,
                                            season = vm.season,
                                            metric = vm.metric,
                                        )
                                    }

                                    3 -> {
                                        PlayerStatsHost(
                                            onOpenH2H = { player ->
                                                vm.openPlayerInH2H(
                                                    H2HPlayer(
                                                        id = player.id,
                                                        name = player.name,
                                                        country = player.country,
                                                    ),
                                                )
                                            },
                                        )
                                    }

                                    else -> {
                                        H2HHost(
                                            initialPlayer = vm.pendingH2HPlayer,
                                            onConsumeInitialPlayer = { vm.consumePendingH2HPlayer() },
                                            canOpenMeeting = { match ->
                                                vm.resolveTournamentForMatch(data, match) != null
                                            },
                                            onOpenMeeting = { match ->
                                                vm.resolveTournamentForMatch(data, match)?.let { (tournament, season) ->
                                                    vm.pushRoute(Route.Detail(tournament.id, season))
                                                }
                                            },
                                            recentRivalries = vm.recentRivalries,
                                            onRivalryLoaded = { a, b -> vm.recordRecentRivalry(a, b) },
                                        )
                                    }
                                }
                            }

                            is Route.Detail -> {
                                val tournament = data.tournament(current.tournamentId, current.season)
                                if (tournament == null) {
                                    vm.popRoute()
                                } else {
                                    TournamentScreen(
                                        data = data,
                                        tournament = tournament,
                                        season = current.season,
                                        liveAceRating =
                                            vm.liveAceByEvent[current.tournamentId].takeIf {
                                                current.season == data.latestSeason
                                            },
                                        onSelectSeason = { selected -> vm.replaceRoute(current.copy(season = selected)) },
                                        onBack = { vm.popRoute() },
                                        isComparing = vm.isComparing(tournament.id),
                                        onToggleCompare = { vm.toggleCompare(tournament.id) },
                                        isFavorite = vm.isFavoriteTournament(tournament.id),
                                        onToggleFavorite = { vm.toggleFavoriteTournament(tournament.id) },
                                    )
                                }
                            }

                            Route.Method -> {
                                MethodScreen(
                                    data = data,
                                    onBack = { vm.popRoute() },
                                )
                            }
                        }
                    }

                    if (route is Route.Tab) {
                        GlassTabBar(
                            items = tabs,
                            selected = route.index.coerceIn(0, tabs.lastIndex),
                            onSelect = { index -> vm.selectTab(index) },
                            modifier =
                                Modifier
                                    .align(Alignment.BottomCenter)
                                    .windowInsetsPadding(
                                        WindowInsets.safeDrawing.only(
                                            WindowInsetsSides.Bottom + WindowInsetsSides.Horizontal,
                                        ),
                                    ).padding(horizontal = 16.dp, vertical = 10.dp)
                                    .onGloballyPositioned { coordinates ->
                                        barHeight = with(density) { coordinates.size.height.toDp() }
                                    }.offset(y = hideOffset),
                        )
                    }
                }
            }
        }
    }
}

private fun Context.isTouchExplorationActive(): Boolean =
    (getSystemService(Context.ACCESSIBILITY_SERVICE) as? AccessibilityManager)
        ?.isTouchExplorationEnabled == true

@Composable
private fun LoadingState(message: String?) {
    val colors = PaceTheme.colors
    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        Text(
            text = message ?: "Reading the dataset…",
            color = colors.textDim,
            modifier = Modifier.padding(32.dp),
            style = TextStyle(fontSize = 14.sp, lineHeight = 21.sp),
            textAlign = TextAlign.Center,
        )
    }
}
