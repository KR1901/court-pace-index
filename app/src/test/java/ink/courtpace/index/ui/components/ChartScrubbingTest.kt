package ink.courtpace.index.ui.components

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class ChartScrubbingTest {
    @Test
    fun snapsToNearestPlottedSeasonWithinBounds() {
        val seasons = listOf(2020f, 2021f, 2022f, 2024f, 2025f)
        val range = 2020f..2025f

        assertEquals(2020f, nearestChartX(seasons, range, offsetX = -50f, width = 500f))
        assertEquals(2020f, nearestChartX(seasons, range, offsetX = 0f, width = 500f))
        assertEquals(2022f, nearestChartX(seasons, range, offsetX = 210f, width = 500f))
        assertEquals(2024f, nearestChartX(seasons, range, offsetX = 390f, width = 500f))
        assertEquals(2025f, nearestChartX(seasons, range, offsetX = 600f, width = 500f))
    }

    @Test
    fun returnsNullForEmptyDataOrZeroWidth() {
        assertNull(nearestChartX(emptyList(), 2020f..2025f, offsetX = 100f, width = 500f))
        assertNull(nearestChartX(listOf(2020f, 2025f), 2020f..2025f, offsetX = 100f, width = 0f))
    }
}
