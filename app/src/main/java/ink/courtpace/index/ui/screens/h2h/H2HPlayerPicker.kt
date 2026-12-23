package ink.courtpace.index.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ink.courtpace.index.core.h2h.H2HPlayer
import ink.courtpace.index.core.h2h.H2HRepository
import ink.courtpace.index.ui.glass.GlassSurface
import ink.courtpace.index.ui.theme.PaceTheme
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay

private const val PLAYER_SEARCH_DEBOUNCE_MILLIS = 350L

private enum class ActivePickerSlot {
    FIRST,
    SECOND,
}

@Composable
internal fun H2HPlayerPickerPair(
    first: H2HPlayer?,
    second: H2HPlayer?,
    onFirstSelected: (H2HPlayer?) -> Unit,
    onSecondSelected: (H2HPlayer?) -> Unit,
    onSwap: () -> Unit,
) {
    val colors = PaceTheme.colors
    val tokens = h2hTokens(colors)
    var activeSlot by remember { mutableStateOf<ActivePickerSlot?>(null) }

    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            PlayerPickerPill(
                modifier = Modifier.weight(1f),
                slotLabel = "PLAYER 1",
                player = first,
                accentColor = tokens.p1Bar,
                active = activeSlot == ActivePickerSlot.FIRST,
                onClick = {
                    activeSlot =
                        if (activeSlot == ActivePickerSlot.FIRST) null else ActivePickerSlot.FIRST
                },
            )

            Box(
                modifier =
                    Modifier
                        .size(36.dp)
                        .clip(CircleShape)
                        .background(tokens.chipBg, CircleShape)
                        .border(1.dp, tokens.chipBorder, CircleShape)
                        .clickable(
                            enabled = first != null || second != null,
                            role = Role.Button,
                            onClick = {
                                activeSlot = null
                                onSwap()
                            },
                        ),
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    text = "⇄",
                    style = TextStyle(fontSize = 15.sp, fontWeight = FontWeight.Bold),
                    color = if (first != null || second != null) colors.text else colors.textFaint,
                )
            }

            PlayerPickerPill(
                modifier = Modifier.weight(1f),
                slotLabel = "PLAYER 2",
                player = second,
                accentColor = tokens.p2Bar,
                active = activeSlot == ActivePickerSlot.SECOND,
                onClick = {
                    activeSlot =
                        if (activeSlot == ActivePickerSlot.SECOND) null else ActivePickerSlot.SECOND
                },
            )
        }

        val slot = activeSlot
        if (slot != null) {
            val selected = if (slot == ActivePickerSlot.FIRST) first else second
            val otherId = if (slot == ActivePickerSlot.FIRST) second?.id else first?.id
            val slotName = if (slot == ActivePickerSlot.FIRST) "Player 1" else "Player 2"
            H2HGlassSearchDrawer(
                slotName = slotName,
                selected = selected,
                otherPlayerId = otherId,
                onSelected = { player ->
                    if (slot == ActivePickerSlot.FIRST) {
                        onFirstSelected(player)
                    } else {
                        onSecondSelected(player)
                    }
                    if (player != null) {
                        activeSlot = null
                    }
                },
                onClose = { activeSlot = null },
            )
        }
    }
}

@Composable
private fun PlayerPickerPill(
    modifier: Modifier,
    slotLabel: String,
    player: H2HPlayer?,
    accentColor: Color,
    active: Boolean,
    onClick: () -> Unit,
) {
    val colors = PaceTheme.colors
    val tokens = h2hTokens(colors)
    val shape = RoundedCornerShape(15.dp)
    val borderColor = if (active || player != null) accentColor.copy(alpha = if (active) 0.9f else 0.55f) else tokens.chipBorder

    Column(
        modifier =
            modifier
                .clip(shape)
                .background(tokens.chipBg, shape)
                .border(1.dp, borderColor, shape)
                .clickable(role = Role.Button, onClick = onClick)
                .padding(horizontal = 11.dp, vertical = 9.dp),
        verticalArrangement = Arrangement.spacedBy(3.dp),
    ) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(5.dp),
        ) {
            Box(Modifier.size(7.dp).background(accentColor, CircleShape))
            Text(
                text = slotLabel,
                style =
                    TextStyle(
                        fontSize = 9.5.sp,
                        fontWeight = FontWeight.Bold,
                        letterSpacing = 0.6.sp,
                    ),
                color = colors.textFaint,
            )
        }
        Text(
            text = player?.name ?: "Select player",
            style =
                TextStyle(
                    fontSize = 12.5.sp,
                    fontWeight = if (player != null) FontWeight.Bold else FontWeight.Medium,
                ),
            color = if (player != null) colors.text else colors.textDim,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

@Composable
private fun H2HGlassSearchDrawer(
    slotName: String,
    selected: H2HPlayer?,
    otherPlayerId: String?,
    onSelected: (H2HPlayer?) -> Unit,
    onClose: () -> Unit,
) {
    val colors = PaceTheme.colors
    val tokens = h2hTokens(colors)
    var query by remember(slotName) { mutableStateOf(selected?.name.orEmpty()) }
    var suggestions by remember(slotName) { mutableStateOf<List<H2HPlayer>>(emptyList()) }
    var searching by remember(slotName) { mutableStateOf(false) }
    var searchError by remember(slotName) { mutableStateOf(false) }

    LaunchedEffect(query, selected?.id, otherPlayerId) {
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

    val drawerShape = RoundedCornerShape(14.dp)
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Row(
            modifier =
                Modifier
                    .fillMaxWidth()
                    .clip(drawerShape)
                    .background(tokens.chipBg, drawerShape)
                    .border(1.dp, tokens.chipBorder, drawerShape)
                    .padding(horizontal = 12.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Box(modifier = Modifier.weight(1f)) {
                if (query.isEmpty()) {
                    Text(
                        text = "Search ATP player for $slotName…",
                        style = TextStyle(fontSize = 12.5.sp),
                        color = colors.textFaint,
                    )
                }
                BasicTextField(
                    value = query,
                    onValueChange = {
                        query = it
                        if (selected != null) onSelected(null)
                    },
                    singleLine = true,
                    textStyle = TextStyle(fontSize = 12.5.sp, color = colors.text),
                    cursorBrush = SolidColor(tokens.p1Bar),
                    modifier = Modifier.fillMaxWidth(),
                )
            }
            Text(
                text = "Done",
                style = TextStyle(fontSize = 11.5.sp, fontWeight = FontWeight.SemiBold),
                color = colors.textDim,
                modifier = Modifier.clickable(role = Role.Button, onClick = onClose),
            )
        }

        if (searching) {
            Text(
                text = "Searching players…",
                style = TextStyle(fontSize = 11.sp),
                color = colors.textFaint,
                modifier = Modifier.padding(start = 6.dp),
            )
        }
        if (searchError) {
            Text(
                text = "Player search is temporarily unavailable.",
                style = TextStyle(fontSize = 11.sp),
                color = colors.textDim,
                modifier = Modifier.padding(start = 6.dp),
            )
        }
        if (suggestions.isNotEmpty()) {
            GlassSurface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(16.dp),
                contentPadding = PaddingValues(6.dp),
                elevation = 6.dp,
            ) {
                suggestions.forEach { player ->
                    Column(
                        modifier =
                            Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(10.dp))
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
                        player.country?.takeIf { it.isNotBlank() }?.let { ioc ->
                            Spacer(Modifier.height(1.dp))
                            Text(
                                text = ioc,
                                style = TextStyle(fontSize = 10.5.sp),
                                color = colors.textFaint,
                            )
                        }
                    }
                }
            }
        }
    }
}
