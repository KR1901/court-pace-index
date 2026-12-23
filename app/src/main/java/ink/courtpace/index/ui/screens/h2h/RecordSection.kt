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
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ink.courtpace.index.core.h2h.H2HRecord
import ink.courtpace.index.core.h2h.H2HSetRecord
import ink.courtpace.index.core.h2h.H2HSurfaceFilter
import ink.courtpace.index.ui.glass.GlassChip
import ink.courtpace.index.ui.glass.GlassSurface
import ink.courtpace.index.ui.glass.SectionLabel
import ink.courtpace.index.ui.theme.PaceTheme
import java.util.Locale

private const val METHODOLOGY_NOTE =
    "Set W/L counts completed sets; Set Win% is sets won ÷ sets played. " +
        "Tiebreak W/L and Win% count completed 7–6 and match tiebreaks won–lost. " +
        "These score-based stats follow the selected year and surface. " +
        "Hard includes unknown venue settings; Indoor/Outdoor Hard require explicit venue classification."

@Composable
internal fun RecordSection(
    currentYear: Int,
    selectedTab: H2HRecordTab,
    onTabSelected: (H2HRecordTab) -> Unit,
    surface: H2HSurfaceFilter,
    onSurface: (H2HSurfaceFilter) -> Unit,
    firstRecord: H2HRecord,
    firstSetRecord: H2HSetRecord,
    secondRecord: H2HRecord,
    secondSetRecord: H2HSetRecord,
) {
    val colors = PaceTheme.colors
    val tokens = h2hTokens(colors)
    var showMethodNote by remember { mutableStateOf(false) }
    val bothEmptyYtd =
        selectedTab == H2HRecordTab.YTD &&
            (firstRecord.matches ?: 0) == 0 &&
            (secondRecord.matches ?: 0) == 0 &&
            firstRecord.matches != null &&
            secondRecord.matches != null

    GlassSurface(
        modifier = Modifier.fillMaxWidth(),
        contentPadding = PaddingValues(16.dp),
        elevation = 12.dp,
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            SectionLabel("SEASON & CAREER RECORD")
            Box(
                modifier =
                    Modifier
                        .size(26.dp)
                        .clip(CircleShape)
                        .background(if (showMethodNote) tokens.p1Soft else tokens.chipBg, CircleShape)
                        .border(
                            1.dp,
                            if (showMethodNote) tokens.p1Bar else tokens.chipBorder,
                            CircleShape,
                        ).clickable(role = Role.Button) { showMethodNote = !showMethodNote },
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    text = "i",
                    style = TextStyle(fontSize = 11.sp, fontWeight = FontWeight.Bold),
                    color = if (showMethodNote) tokens.p1Text else colors.textDim,
                )
            }
        }

        AnimatedVisibility(visible = showMethodNote) {
            val noteShape = RoundedCornerShape(14.dp)
            Text(
                text = METHODOLOGY_NOTE,
                style = TextStyle(fontSize = 11.sp, lineHeight = 16.sp),
                color = colors.textDim,
                modifier =
                    Modifier
                        .fillMaxWidth()
                        .padding(top = 10.dp)
                        .clip(noteShape)
                        .background(tokens.p1Soft, noteShape)
                        .border(1.dp, tokens.p1Bar.copy(alpha = 0.6f), noteShape)
                        .padding(horizontal = 12.dp, vertical = 10.dp),
            )
        }

        Spacer(Modifier.height(10.dp))
        RecordTabSegmentedControl(
            currentYear = currentYear,
            selected = selectedTab,
            onSelect = onTabSelected,
        )

        Spacer(Modifier.height(10.dp))
        Row(
            modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            H2HSurfaceFilter.entries.forEach { option ->
                GlassChip(
                    text = option.label,
                    selected = surface == option,
                    onClick = { onSurface(option) },
                    selectionRole = Role.RadioButton,
                )
            }
        }

        if (bothEmptyYtd) {
            Spacer(Modifier.height(12.dp))
            Column(
                modifier =
                    Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(14.dp))
                        .background(tokens.chipBg)
                        .padding(horizontal = 14.dp, vertical = 16.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(3.dp),
            ) {
                Text(
                    text = "0–0 vs 0–0 in $currentYear",
                    style = TextStyle(fontSize = 12.5.sp, fontWeight = FontWeight.Bold, fontFeatureSettings = "tnum"),
                    color = colors.text,
                )
                Text(
                    text = "No tour-level matches recorded in $currentYear (${surface.label}) for either player.",
                    style = TextStyle(fontSize = 11.5.sp),
                    color = colors.textDim,
                    textAlign = TextAlign.Center,
                )
            }
        } else {
            Spacer(Modifier.height(12.dp))
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Text(
                    text = formatRecordWl(firstRecord),
                    modifier = Modifier.weight(1f),
                    style =
                        TextStyle(
                            fontSize = 21.sp,
                            fontWeight = FontWeight.ExtraBold,
                            letterSpacing = (-0.6).sp,
                            fontFeatureSettings = "tnum",
                        ),
                    color = tokens.p1Text,
                )
                Text(
                    text = "MATCH W/L",
                    style =
                        TextStyle(
                            fontSize = 9.5.sp,
                            fontWeight = FontWeight.SemiBold,
                            letterSpacing = 0.6.sp,
                        ),
                    color = colors.textFaint,
                    textAlign = TextAlign.Center,
                )
                Text(
                    text = formatRecordWl(secondRecord),
                    modifier = Modifier.weight(1f),
                    style =
                        TextStyle(
                            fontSize = 21.sp,
                            fontWeight = FontWeight.ExtraBold,
                            letterSpacing = (-0.6).sp,
                            fontFeatureSettings = "tnum",
                        ),
                    color = tokens.p2Text,
                    textAlign = TextAlign.End,
                )
            }

            Spacer(Modifier.height(10.dp))
            Column(verticalArrangement = Arrangement.spacedBy(9.dp)) {
                ComparisonStatRow(
                    leftText = formatRecordPercent(firstRecord.winPercentage),
                    label = "Win %",
                    rightText = formatRecordPercent(secondRecord.winPercentage),
                    leftValue = firstRecord.winPercentage,
                    rightValue = secondRecord.winPercentage,
                )
                ComparisonStatRow(
                    leftText = firstRecord.titles.toString(),
                    label = "Titles",
                    rightText = secondRecord.titles.toString(),
                    leftValue = firstRecord.titles.toDouble(),
                    rightValue = secondRecord.titles.toDouble(),
                )
                H2HSetSummary(
                    first = firstSetRecord,
                    second = secondSetRecord,
                )
            }

            Spacer(Modifier.height(10.dp))
            Text(
                text =
                    if (firstRecord.matches == null || secondRecord.matches == null) {
                        "W/L archive coverage unavailable for one or both players"
                    } else {
                        "${firstRecord.matches} and ${secondRecord.matches} matches in this view"
                    },
                style = TextStyle(fontSize = 10.5.sp, fontFeatureSettings = "tnum"),
                color = colors.textFaint,
            )
        }
    }
}

@Composable
private fun RecordTabSegmentedControl(
    currentYear: Int,
    selected: H2HRecordTab,
    onSelect: (H2HRecordTab) -> Unit,
) {
    val colors = PaceTheme.colors
    val tokens = h2hTokens(colors)
    val options =
        listOf(
            H2HRecordTab.CAREER to "Career",
            H2HRecordTab.YTD to "$currentYear YTD",
        )
    Row(
        modifier =
            Modifier
                .fillMaxWidth()
                .clip(CircleShape)
                .background(tokens.chipBg, CircleShape)
                .border(1.dp, tokens.chipBorder, CircleShape)
                .padding(3.dp)
                .selectableGroup(),
        horizontalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        options.forEach { (tab, label) ->
            val active = tab == selected
            val fill by animateColorAsState(
                targetValue = if (active) tokens.p1Soft else Color.Transparent,
                animationSpec = tween(200),
                label = "recordTabFill",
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
                            onClick = { onSelect(tab) },
                        ).padding(vertical = 8.dp),
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    text = label,
                    style =
                        TextStyle(
                            fontSize = 12.sp,
                            fontWeight = if (active) FontWeight.SemiBold else FontWeight.Medium,
                        ),
                    color = if (active) colors.text else colors.textDim,
                )
            }
        }
    }
}

private fun formatRecordWl(record: H2HRecord): String =
    if (record.wins == null || record.losses == null) "—" else "${record.wins}–${record.losses}"

private fun formatRecordPercent(value: Double?): String = value?.let { String.format(Locale.ROOT, "%.1f%%", it) } ?: "—"
