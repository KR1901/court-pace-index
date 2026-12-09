package ink.courtpace.index.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import ink.courtpace.index.ui.theme.PaceTheme

@Composable
internal fun CompareContentSurface(
    modifier: Modifier = Modifier,
    contentPadding: PaddingValues = PaddingValues(16.dp),
    content: @Composable ColumnScope.() -> Unit,
) {
    val colors = PaceTheme.colors
    val shape = RoundedCornerShape(22.dp)
    val fill =
        if (colors.isDark) {
            Color.White.copy(alpha = 0.055f)
        } else {
            Color.White.copy(alpha = 0.76f)
        }
    val rim = Color.White.copy(alpha = if (colors.isDark) 0.10f else 0.88f)
    Column(
        modifier =
            modifier
                .clip(shape)
                .background(fill, shape)
                .border(1.dp, rim, shape)
                .padding(contentPadding),
        content = content,
    )
}
