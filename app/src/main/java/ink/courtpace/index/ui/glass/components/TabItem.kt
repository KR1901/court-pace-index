package ink.courtpace.index.ui.glass

import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ink.courtpace.index.ui.theme.PaceTheme

@Composable
internal fun TabItem(
    glyph: Glyph,
    label: String,
    selected: Boolean,
    onClick: () -> Unit,
    labelFontSize: androidx.compose.ui.unit.TextUnit = 10.sp,
    modifier: Modifier = Modifier,
) {
    val colors = PaceTheme.colors
    val interaction = remember { MutableInteractionSource() }
    // Concentric with the capsule: 30dp outer radius less the 6dp bar padding.
    val pill = RoundedCornerShape(24.dp)
    val tint by animateColorAsState(
        targetValue =
            if (selected) {
                colors.accent.copy(alpha = if (colors.isDark) 0.24f else 0.30f)
            } else {
                Color.Transparent
            },
        animationSpec = tween(280),
        label = "tabTint",
    )
    val iconColor by animateColorAsState(
        targetValue = if (selected) colors.accent else colors.textDim,
        animationSpec = tween(280),
        label = "tabIcon",
    )
    Column(
        modifier =
            modifier
                .clip(pill)
                .background(tint, pill)
                .selectable(
                    selected = selected,
                    interactionSource = interaction,
                    indication = null,
                    role = Role.Tab,
                    onClick = onClick,
                ),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center,
    ) {
        NavGlyph(glyph = glyph, color = iconColor)
        Spacer(Modifier.height(4.dp))
        Text(
            text = label,
            style =
                TextStyle(
                    fontSize = labelFontSize,
                    fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Medium,
                    letterSpacing = 0.2.sp,
                ),
            color = if (selected) colors.text else colors.textDim,
            maxLines = 1,
        )
    }
}
