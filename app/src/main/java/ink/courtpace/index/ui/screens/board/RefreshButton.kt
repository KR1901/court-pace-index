package ink.courtpace.index.ui.screens

import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import ink.courtpace.index.ui.glass.GlassSurface
import ink.courtpace.index.ui.theme.PaceTheme

private const val REFRESH_ARC_INSET_FRACTION = 0.12f
private const val REFRESH_ARC_SIZE_FRACTION = 0.76f

@Composable
internal fun RefreshButton(
    refreshing: Boolean,
    onClick: () -> Unit,
) {
    val colors = PaceTheme.colors
    val reduceMotion =
        ink.courtpace.index.ui.glass
            .rememberReduceMotion()
    val rotation by animateFloatAsState(
        targetValue = if (refreshing && !reduceMotion) 360f else 0f,
        animationSpec =
            if (refreshing && !reduceMotion) {
                infiniteRepeatable(tween(900, easing = LinearEasing), RepeatMode.Restart)
            } else {
                tween(220)
            },
        label = "refresh",
    )
    val label = if (refreshing) "Checking for updates" else "Refresh pace data"
    GlassSurface(
        modifier =
            Modifier
                .size(48.dp)
                .semantics { contentDescription = label }
                .clickable(
                    enabled = !refreshing,
                    role = Role.Button,
                ) { onClick() },
        shape = RoundedCornerShape(17.dp),
        intensity = if (refreshing) 1.2f else 0.92f,
        elevation = 9.dp,
        contentPadding = PaddingValues(0.dp),
    ) {
        Box(
            Modifier.size(48.dp),
            contentAlignment = Alignment.Center,
        ) {
            Canvas(Modifier.size(21.dp).graphicsLayer { rotationZ = rotation }) {
                val w = size.width
                val tint = colors.accent
                val stroke = Stroke(width = w * 0.105f, cap = StrokeCap.Round)
                drawArc(
                    color = tint,
                    startAngle = 60f,
                    sweepAngle = 280f,
                    useCenter = false,
                    topLeft = Offset(w * REFRESH_ARC_INSET_FRACTION, w * REFRESH_ARC_INSET_FRACTION),
                    size = Size(w * REFRESH_ARC_SIZE_FRACTION, w * REFRESH_ARC_SIZE_FRACTION),
                    style = stroke,
                )
                // One solid arrowhead keeps the refresh mark crisp; separate stroked
                // branches can visually overlap the circular stroke at small dp sizes.
                val arrowHead =
                    Path().apply {
                        moveTo(w * 0.89f, w * 0.33f)
                        lineTo(w * 0.65f, w * 0.27f)
                        lineTo(w * REFRESH_ARC_SIZE_FRACTION, w * 0.52f)
                        close()
                    }
                drawPath(arrowHead, tint)
            }
        }
    }
}
