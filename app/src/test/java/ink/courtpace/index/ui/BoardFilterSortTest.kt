package ink.courtpace.index.ui

import ink.courtpace.index.core.analytics.Ranked
import ink.courtpace.index.core.model.Level
import ink.courtpace.index.core.model.LiveEvent
import ink.courtpace.index.core.model.Surface
import ink.courtpace.index.core.model.Tournament
import ink.courtpace.index.ui.screens.BoardSortOrder
import ink.courtpace.index.ui.screens.filterAndSortBoardRows
import ink.courtpace.index.ui.screens.filterLiveBoardRows
import org.junit.Assert.assertEquals
import org.junit.Test

class BoardFilterSortTest {
    private val rows =
        listOf(
            Ranked(
                rank = 1,
                tournament = Tournament("cincinnati", "Cincinnati", "Mason", "USA", Surface.HARD, false, Level.M1000),
                value = 43.2,
                delta = 2.4,
                previousValue = 40.8,
            ),
            Ranked(
                rank = 2,
                tournament = Tournament("wimbledon", "Wimbledon", "London", "GBR", Surface.GRASS, false, Level.GS),
                value = 39.5,
                delta = -0.8,
                previousValue = 40.3,
            ),
            Ranked(
                rank = 3,
                tournament = Tournament("rolandgarros", "Roland Garros", "Paris", "FRA", Surface.CLAY, false, Level.GS),
                value = 28.1,
                delta = null,
                previousValue = null,
            ),
        )

    @Test
    fun filtersByQueryAcrossNameLocationAndSurface() {
        assertEquals(
            listOf("wimbledon"),
            filterAndSortBoardRows(rows, query = "london", sortOrder = BoardSortOrder.FASTEST).map { it.tournament.id },
        )
        assertEquals(
            listOf("rolandgarros"),
            filterAndSortBoardRows(rows, query = "clay", sortOrder = BoardSortOrder.FASTEST).map { it.tournament.id },
        )
    }

    @Test
    fun sortsByFastestSlowestAndYearOverYearDelta() {
        assertEquals(
            listOf("cincinnati", "wimbledon", "rolandgarros"),
            filterAndSortBoardRows(rows, query = "", sortOrder = BoardSortOrder.FASTEST).map { it.tournament.id },
        )
        assertEquals(
            listOf("rolandgarros", "wimbledon", "cincinnati"),
            filterAndSortBoardRows(rows, query = "", sortOrder = BoardSortOrder.SLOWEST).map { it.tournament.id },
        )
        assertEquals(
            listOf("cincinnati", "wimbledon", "rolandgarros"),
            filterAndSortBoardRows(rows, query = "", sortOrder = BoardSortOrder.YOY).map { it.tournament.id },
        )
    }

    @Test
    fun restrictsToFavoritesWhenFavoritesOnlyIsEnabled() {
        val filtered =
            filterAndSortBoardRows(
                rows = rows,
                query = "",
                sortOrder = BoardSortOrder.FASTEST,
                favoritesOnly = true,
                favoriteIds = setOf("rolandgarros"),
            )
        assertEquals(listOf("rolandgarros"), filtered.map { it.tournament.id })
    }

    @Test
    fun filtersLiveRowsBySearchSurfaceAndFavorites() {
        val liveRows = rows.map { it.tournament to LiveEvent(t = it.tournament.id, s = 2026) }
        val filtered =
                filterLiveBoardRows(
                    rows = liveRows,
                    query = "paris",
                    surfaces = setOf(Surface.CLAY),
                    favoritesOnly = true,
                    favoriteIds = setOf("rolandgarros"),
                )
        assertEquals(listOf("rolandgarros"), filtered.map { it.first.id })
    }
}

