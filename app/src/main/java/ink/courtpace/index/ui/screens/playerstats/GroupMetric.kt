package ink.courtpace.index.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ink.courtpace.index.ui.theme.PaceTheme

@Composable
internal fun GroupMetric(
    label: String,
    value: String,
    modifier: Modifier = Modifier,
) {
    val colors = PaceTheme.colors
    Column(
        modifier =
            modifier
                .clip(RoundedCornerShape(14.dp))
                .background(colors.accentSoft.copy(alpha = 0.45f))
                .padding(horizontal = 9.dp, vertical = 10.dp),
        verticalArrangement = Arrangement.spacedBy(3.dp),
    ) {
        Text(label, style = TextStyle(fontSize = 10.sp), color = colors.textFaint)
        Text(value, style = TextStyle(fontSize = 15.sp, fontWeight = FontWeight.Bold), color = colors.text)
    }
}
