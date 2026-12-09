package ink.courtpace.index.ui.screens

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ink.courtpace.index.core.h2h.H2HRecord
import ink.courtpace.index.core.h2h.H2HSurfaceFilter
import ink.courtpace.index.ui.glass.GlassChip
import ink.courtpace.index.ui.glass.GlassNote
import ink.courtpace.index.ui.glass.GlassSurface
import ink.courtpace.index.ui.glass.HairLine
import ink.courtpace.index.ui.glass.SectionLabel
import ink.courtpace.index.ui.theme.PaceTheme

@Composable
internal fun RecordSection(
    title: String,
    surface: H2HSurfaceFilter,
    onSurface: (H2HSurfaceFilter) -> Unit,
    firstName: String,
    firstRecord: H2HRecord,
    firstSetRecord: ink.courtpace.index.core.h2h.H2HSetRecord,
    secondName: String,
    secondRecord: H2HRecord,
    secondSetRecord: ink.courtpace.index.core.h2h.H2HSetRecord,
) {
    val colors = PaceTheme.colors
    Column(verticalArrangement = Arrangement.spacedBy(9.dp)) {
        SectionLabel(title)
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
        GlassNote(
            "Set W/L counts completed sets; Set Win% is sets won ÷ sets played. " +
                "Tiebreak W/L and Win% count completed 7–6 and match tiebreaks won–lost. " +
                "Tiebreak Win% is tiebreaks won ÷ tiebreaks played. " +
                "These score-based stats follow the selected year and surface. " +
                "Hard includes unknown venue settings; Indoor/Outdoor Hard require explicit venue classification.",
        )
        GlassSurface(
            modifier = Modifier.fillMaxWidth(),
            contentPadding = PaddingValues(14.dp),
            elevation = 10.dp,
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                RecordPlayerColumn(
                    modifier = Modifier.weight(1f),
                    name = firstName,
                    record = firstRecord,
                    setRecord = firstSetRecord,
                )
                RecordPlayerColumn(
                    modifier = Modifier.weight(1f),
                    name = secondName,
                    record = secondRecord,
                    setRecord = secondSetRecord,
                )
            }
            HairLine(Modifier.padding(vertical = 9.dp))
            Text(
                text =
                    if (firstRecord.matches == null || secondRecord.matches == null) {
                        "W/L archive coverage unavailable for one or both players"
                    } else {
                        "${firstRecord.matches} and ${secondRecord.matches} matches in this view"
                    },
                style = TextStyle(fontSize = 10.5.sp),
                color = colors.textFaint,
            )
        }
    }
}
