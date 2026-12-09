package ink.courtpace.index.ui.screens

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ink.courtpace.index.core.h2h.H2HPlayer
import ink.courtpace.index.core.h2h.H2HRepository
import ink.courtpace.index.ui.glass.GlassSurface
import ink.courtpace.index.ui.theme.PaceTheme
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay

private const val PLAYER_SEARCH_DEBOUNCE_MILLIS = 350L

@Composable
internal fun H2HPlayerPicker(
    label: String,
    selected: H2HPlayer?,
    otherPlayerId: String?,
    onSelected: (H2HPlayer?) -> Unit,
) {
    val colors = PaceTheme.colors
    var query by remember { mutableStateOf(selected?.name.orEmpty()) }
    var suggestions by remember { mutableStateOf<List<H2HPlayer>>(emptyList()) }
    var searching by remember { mutableStateOf(false) }
    var searchError by remember { mutableStateOf(false) }

    LaunchedEffect(query, selected?.id) {
        val cleaned = query.trim()
        if (cleaned.length < 2 || cleaned.equals(selected?.name, ignoreCase = true)) {
            suggestions = emptyList()
            searching = false
            searchError = false
            return@LaunchedEffect
        }
        delay(PLAYER_SEARCH_DEBOUNCE_MILLIS)
        searching = true
        searchError = false
        try {
            suggestions =
                H2HRepository
                    .searchPlayers(cleaned)
                    .filter { it.id != otherPlayerId }
            searchError = false
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (_: Exception) {
            suggestions = emptyList()
            searchError = true
        } finally {
            searching = false
        }
    }

    androidx.compose.material3.OutlinedTextField(
        value = query,
        onValueChange = {
            query = it
            if (selected != null) onSelected(null)
        },
        modifier = Modifier.fillMaxWidth(),
        singleLine = true,
        label = { Text(label) },
        placeholder = { Text("Search ATP player") },
    )

    if (searching) {
        Text(
            text = "Searching players…",
            style = TextStyle(fontSize = 11.sp),
            color = colors.textFaint,
            modifier = Modifier.padding(start = 8.dp, top = 4.dp),
        )
    }
    if (searchError) {
        Text(
            text = "Player search is temporarily unavailable.",
            style = TextStyle(fontSize = 11.sp),
            color = colors.textDim,
        )
    }
    if (suggestions.isNotEmpty()) {
        GlassSurface(
            modifier = Modifier.fillMaxWidth(),
            contentPadding = PaddingValues(6.dp),
            elevation = 6.dp,
        ) {
            suggestions.forEach { player ->
                Column(
                    modifier =
                        Modifier
                            .fillMaxWidth()
                            .clickable {
                                query = player.name
                                suggestions = emptyList()
                                onSelected(player)
                            }.padding(horizontal = 10.dp, vertical = 8.dp),
                ) {
                    Text(
                        text = player.name,
                        style = TextStyle(fontSize = 13.sp, fontWeight = FontWeight.SemiBold),
                        color = colors.text,
                    )
                    player.country?.let {
                        Text(
                            text = it,
                            style = TextStyle(fontSize = 10.5.sp),
                            color = colors.textFaint,
                        )
                    }
                }
            }
        }
    }
}
