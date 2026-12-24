package ink.courtpace.index.ui.components

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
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
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ink.courtpace.index.ui.theme.PaceTheme
import ink.courtpace.index.ui.theme.readableAccent
import kotlin.math.abs

private const val CHART_SCRUB_DASH_LENGTH = 5f

data class ChartPoint(
    val x: Float,
    val y: Float,
)

/** Evenly spaced ticks on round numbers, so an axis reads 20/30/40 rather than 16/34/52. */
internal fun niceTicks(
    range: ClosedFloatingPointRange<Float>,
    count: Int,
): List<Float> {
    val span = range.endInclusive - range.start
    if (span <= 0f || count < 2) return listOf(range.start)
    val rawStep = span / (count - 1)
    val magnitude = Math.pow(10.0, kotlin.math.floor(kotlin.math.log10(rawStep.toDouble()))).toFloat()
    val step =
        listOf(1f, 2f, 2.5f, 5f, 10f)
            .map { it * magnitude }
            .firstOrNull { it >= rawStep }
            ?: (10f * magnitude)
    val first = kotlin.math.ceil(range.start / step) * step
    val out = mutableListOf<Float>()
    var value = first
    while (value <= range.endInclusive + 1e-4f) {
        out.add(kotlin.math.round(value * 100f) / 100f)
        value += step
    }
    return if (out.isEmpty()) listOf(range.start) else out
}

internal fun nearestChartX(
    xValues: List<Float>,
    xRange: ClosedFloatingPointRange<Float>,
    offsetX: Float,
    width: Float,
): Float? {
    if (xValues.isEmpty() || width <= 0f) return null
    val spanX = (xRange.endInclusive - xRange.start).let { if (it > 0f) it else 1f }
    val fraction = (offsetX / width).coerceIn(0f, 1f)
    val rawX = xRange.start + fraction * spanX
    return xValues.minByOrNull { abs(it - rawX) }
}

data class ChartSeries(
    val label: String,
    val color: Color,
    val points: List<ChartPoint>,
)

/** A concise spoken equivalent of the plotted values for non-visual chart users. */
internal fun lineChartDescription(
    series: List<ChartSeries>,
    xLabel: (Float) -> String,
    yLabel: (Float) -> String,
    referenceLabel: String?,
): String {
    val summaries =
        series.map { line ->
            val points =
                line.points
                    .filter { it.x.isFinite() && it.y.isFinite() }
                    .sortedBy { it.x }
            if (points.isEmpty()) {
                "${line.label}: no readings"
            } else {
                val first = points.first()
                val last = points.last()
                val low = points.minBy { it.y }
                val high = points.maxBy { it.y }
                "${line.label}: ${points.size} readings, from ${xLabel(first.x)} at ${yLabel(first.y)} " +
                    "to ${xLabel(last.x)} at ${yLabel(last.y)}; low ${yLabel(low.y)} in ${xLabel(low.x)}, " +
                    "high ${yLabel(high.y)} in ${xLabel(high.x)}"
            }
        }
    return (summaries + listOfNotNull(referenceLabel?.let { "Reference: $it" }))
        .joinToString(". ")
        .ifBlank { "Line chart with no readings" }
}

/**
 * Line chart with a fixed y-axis on the left, season labels underneath, and interactive tap/drag
 * scrubbing to inspect exact season values. Missing seasons are drawn as gaps rather than joined
 * up, because a straight line across a COVID year would be an invented reading.
 */
@Suppress("CyclomaticComplexMethod")
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun LineChart(
    series: List<ChartSeries>,
    xRange: ClosedFloatingPointRange<Float>,
    yRange: ClosedFloatingPointRange<Float>,
    modifier: Modifier = Modifier,
    chartHeight: Dp = 170.dp,
    yTicks: Int = 3,
    yLabel: (Float) -> String,
    xLabel: (Float) -> String,
    referenceY: Float? = null,
    referenceLabel: String? = null,
) {
    val colors = PaceTheme.colors
    val axisWidth = 38.dp
    val ticks = niceTicks(yRange, yTicks)
    val chartDescription = lineChartDescription(series, xLabel, yLabel, referenceLabel)
    val allXValues =
        remember(series) {
            series
                .flatMap { it.points }
                .map { it.x }
                .filter { it.isFinite() }
                .distinct()
                .sorted()
        }
    var selectedX by remember(series, xRange) { mutableStateOf<Float?>(null) }

    fun nearestXForOffset(
        offsetX: Float,
        width: Float,
    ): Float? = nearestChartX(allXValues, xRange, offsetX, width)

    Column(modifier.fillMaxWidth()) {
        val activeX = selectedX
        if (activeX != null) {
            val activeEntries =
                series.mapNotNull { line ->
                    val pt = line.points.firstOrNull { abs(it.x - activeX) < 0.01f }
                    pt?.let { Triple(line.label.substringBefore(" · "), line.color, yLabel(it.y)) }
                }
            Row(
                modifier =
                    Modifier
                        .fillMaxWidth()
                        .padding(bottom = 8.dp)
                        .clip(RoundedCornerShape(12.dp))
                        .background(Color.White.copy(alpha = if (colors.isDark) 0.07f else 0.65f))
                        .padding(horizontal = 10.dp, vertical = 6.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Text(
                    text = xLabel(activeX),
                    style =
                        TextStyle(
                            fontSize = 11.5.sp,
                            fontWeight = FontWeight.Bold,
                            fontFeatureSettings = "tnum",
                        ),
                    color = colors.readableAccent(),
                )
                FlowRow(
                    modifier = Modifier.weight(1f),
                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                    verticalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    activeEntries.forEach { (name, color, formatted) ->
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Box(Modifier.size(6.dp).background(color, CircleShape))
                            Spacer(Modifier.width(4.dp))
                            Text(
                                text = if (series.size == 1) formatted else "$name $formatted",
                                style =
                                    TextStyle(
                                        fontSize = 11.sp,
                                        fontWeight = FontWeight.SemiBold,
                                        fontFeatureSettings = "tnum",
                                    ),
                                color = colors.text,
                            )
                        }
                    }
                }
                Text(
                    text = "×",
                    style = TextStyle(fontSize = 14.sp, fontWeight = FontWeight.Bold),
                    color = colors.textFaint,
                    modifier =
                        Modifier
                            .clickable(role = Role.Button, onClickLabel = "Clear chart selection") {
                                selectedX = null
                            }.padding(horizontal = 4.dp),
                )
            }
        } else if (allXValues.size > 1) {
            Text(
                text = "Tap or drag chart to inspect exact seasons",
                style = TextStyle(fontSize = 10.sp),
                color = colors.textFaint,
                modifier = Modifier.padding(bottom = 6.dp),
            )
        }

        Row(Modifier.fillMaxWidth()) {
            Column(
                Modifier
                    .width(axisWidth)
                    .height(chartHeight),
                verticalArrangement = Arrangement.SpaceBetween,
                horizontalAlignment = Alignment.End,
            ) {
                ticks.asReversed().forEach { value ->
                    Text(
                        text = yLabel(value),
                        style = TextStyle(fontSize = 9.5.sp, fontFeatureSettings = "tnum"),
                        color = colors.textFaint,
                    )
                }
            }
            Spacer(Modifier.width(8.dp))
            Canvas(
                Modifier
                    .weight(1f)
                    .height(chartHeight)
                    .semantics { contentDescription = chartDescription }
                    .pointerInput(allXValues, xRange) {
                        detectTapGestures { offset ->
                            val snapped = nearestXForOffset(offset.x, size.width.toFloat())
                            selectedX = if (snapped != null && snapped == selectedX) null else snapped
                        }
                    }.pointerInput(allXValues, xRange) {
                        detectHorizontalDragGestures { change, _ ->
                            change.consume()
                            selectedX = nearestXForOffset(change.position.x, size.width.toFloat())
                        }
                    },
            ) {
                val w = size.width
                val h = size.height
                // A single point, or a flat series, gives a zero-width axis: dividing by it
                // would put every coordinate at NaN. Give the axis a unit of room instead.
                val spanX = (xRange.endInclusive - xRange.start).let { if (it > 0f) it else 1f }
                val spanY = (yRange.endInclusive - yRange.start).let { if (it > 0f) it else 1f }

                fun px(x: Float): Float = ((x - xRange.start) / spanX) * w

                fun py(y: Float): Float = h - ((y - yRange.start) / spanY) * h

                // grid
                ticks.forEach { tick ->
                    val y = py(tick)
                    drawLine(
                        color = Color.White.copy(alpha = if (colors.isDark) 0.07f else 0.5f),
                        start = Offset(0f, y),
                        end = Offset(w, y),
                        strokeWidth = 1f,
                    )
                }

                referenceY?.let { reference ->
                    if (reference in yRange.start..yRange.endInclusive) {
                        drawLine(
                            color = colors.textFaint.copy(alpha = 0.5f),
                            start = Offset(0f, py(reference)),
                            end = Offset(w, py(reference)),
                            strokeWidth = 1.2f,
                            pathEffect = PathEffect.dashPathEffect(floatArrayOf(6f, 6f)),
                        )
                    }
                }

                activeX?.let { scrubbedX ->
                    val cx = px(scrubbedX)
                    drawLine(
                        color = colors.textDim.copy(alpha = 0.45f),
                        start = Offset(cx, 0f),
                        end = Offset(cx, h),
                        strokeWidth = 1.5f,
                        pathEffect = PathEffect.dashPathEffect(floatArrayOf(CHART_SCRUB_DASH_LENGTH, CHART_SCRUB_DASH_LENGTH)),
                    )
                }

                series.forEach { line ->
                    val sorted =
                        line.points
                            .filter { it.x.isFinite() && it.y.isFinite() }
                            .sortedBy { it.x }
                    sorted.zipWithNext { a, b ->
                        // Only join consecutive seasons; a gap stays a gap.
                        if (b.x - a.x <= 1.01f) {
                            drawLine(
                                color = line.color,
                                start = Offset(px(a.x), py(a.y)),
                                end = Offset(px(b.x), py(b.y)),
                                strokeWidth = 3f,
                                cap = StrokeCap.Round,
                            )
                        }
                    }
                    sorted.forEach { point ->
                        val isSelected = activeX != null && abs(point.x - activeX) < 0.01f
                        drawCircle(
                            color = line.color.copy(alpha = if (isSelected) 0.35f else 0.30f),
                            radius = if (isSelected) 12f else 7f,
                            center = Offset(px(point.x), py(point.y)),
                        )
                        drawCircle(
                            color = line.color,
                            radius = if (isSelected) 5.5f else 3.6f,
                            center = Offset(px(point.x), py(point.y)),
                        )
                    }
                }
            }
        }

        Row(Modifier.fillMaxWidth().padding(start = axisWidth + 8.dp, top = 6.dp)) {
            listOf(xRange.start, (xRange.start + xRange.endInclusive) / 2f, xRange.endInclusive).forEach { x ->
                Text(
                    text = xLabel(x),
                    style = TextStyle(fontSize = 9.5.sp, fontFeatureSettings = "tnum"),
                    color = colors.textFaint,
                    modifier = Modifier.weight(1f),
                )
            }
        }
        if (referenceY != null && referenceLabel != null) {
            Spacer(Modifier.height(6.dp))
            Text(
                text = referenceLabel,
                style = TextStyle(fontSize = 10.sp),
                color = colors.textFaint,
            )
        }
    }
}

/**
 * Two dots on one track: where the physical CPI places a court, and where the ace-based
 * rating places it. The distance between them is the disagreement.
 */
@Composable
fun DumbbellRow(
    label: String,
    leftPercentile: Float,
    rightPercentile: Float,
    leftColor: Color,
    rightColor: Color,
    modifier: Modifier = Modifier,
) {
    val colors = PaceTheme.colors
    Column(modifier.fillMaxWidth().padding(vertical = 7.dp)) {
        Text(
            text = label,
            style = TextStyle(fontSize = 13.sp, fontWeight = FontWeight.Medium),
            color = colors.text,
        )
        Spacer(Modifier.height(7.dp))
        Canvas(
            Modifier
                .fillMaxWidth()
                .height(16.dp),
        ) {
            val y = size.height / 2f
            val left = leftPercentile.coerceIn(0f, 1f) * size.width
            val right = rightPercentile.coerceIn(0f, 1f) * size.width
            drawLine(
                color = Color.White.copy(alpha = if (colors.isDark) 0.12f else 0.55f),
                start = Offset(0f, y),
                end = Offset(size.width, y),
                strokeWidth = 4f,
                cap = StrokeCap.Round,
            )
            drawLine(
                color = colors.textFaint.copy(alpha = 0.5f),
                start = Offset(minOf(left, right), y),
                end = Offset(maxOf(left, right), y),
                strokeWidth = 3f,
                cap = StrokeCap.Round,
            )
            drawCircle(leftColor, radius = 7f, center = Offset(left, y))
            drawCircle(rightColor, radius = 7f, center = Offset(right, y))
        }
    }
}

/** Horizontal magnitude bar used inside list rows. */
@Composable
fun ValueBar(
    fraction: Float,
    color: Color,
    modifier: Modifier = Modifier,
    height: Dp = 5.dp,
) {
    val colors = PaceTheme.colors
    Canvas(modifier.fillMaxWidth().height(height)) {
        val radius =
            androidx.compose.ui.geometry
                .CornerRadius(size.height / 2)
        drawRoundRect(
            color = Color.White.copy(alpha = if (colors.isDark) 0.10f else 0.55f),
            cornerRadius = radius,
        )
        drawRoundRect(
            color = color,
            size =
                androidx.compose.ui.geometry.Size(
                    (size.width * fraction.coerceIn(0f, 1f)).coerceAtLeast(size.height),
                    size.height,
                ),
            cornerRadius = radius,
        )
    }
}

/** Vertical bar for comparing surface averages. */
@Composable
fun SurfaceBar(
    label: String,
    value: Float,
    max: Float,
    color: Color,
    modifier: Modifier = Modifier,
    caption: String? = null,
) {
    val colors = PaceTheme.colors
    Column(modifier, horizontalAlignment = Alignment.CenterHorizontally) {
        Canvas(
            Modifier
                .width(46.dp)
                .height(120.dp),
        ) {
            val scale = if (max > 0f) max else 1f
            val fraction = (value / scale).coerceIn(0f, 1f)
            val barHeight = size.height * fraction
            drawRoundRect(
                color = Color.White.copy(alpha = if (colors.isDark) 0.08f else 0.5f),
                cornerRadius =
                    androidx.compose.ui.geometry
                        .CornerRadius(size.width / 2),
            )
            drawRoundRect(
                color = color,
                topLeft = Offset(0f, size.height - barHeight),
                size =
                    androidx.compose.ui.geometry
                        .Size(size.width, barHeight),
                cornerRadius =
                    androidx.compose.ui.geometry
                        .CornerRadius(size.width / 2),
            )
        }
        Spacer(Modifier.height(8.dp))
        Text(
            text = label,
            style = TextStyle(fontSize = 11.sp, fontWeight = FontWeight.Medium),
            color = colors.textDim,
        )
        if (caption != null) {
            Text(
                text = caption,
                style = TextStyle(fontSize = 10.sp),
                color = colors.textFaint,
            )
        }
    }
}

/** Faint stroke used to separate sections without a hard rule. */
@Composable
fun ChartLegend(
    entries: List<Pair<String, Color>>,
    modifier: Modifier = Modifier,
) {
    val colors = PaceTheme.colors
    // Each entry gets the full available width. A single horizontal Row makes later
    // labels progressively narrower, which can force long tournament names into
    // character-by-character vertical wrapping on phone-sized screens.
    Column(
        modifier.fillMaxWidth(),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        entries.forEach { (label, color) ->
            Row(
                Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Canvas(Modifier.width(14.dp).height(4.dp)) {
                    drawLine(
                        color = color,
                        start = Offset(0f, size.height / 2),
                        end = Offset(size.width, size.height / 2),
                        strokeWidth = 3.5f,
                        cap = StrokeCap.Round,
                    )
                }
                Spacer(Modifier.width(6.dp))
                Text(
                    text = label,
                    style = TextStyle(fontSize = 10.5.sp, lineHeight = 14.sp),
                    color = colors.textDim,
                    modifier = Modifier.weight(1f),
                )
            }
        }
    }
}

/** Small dot-and-label key for the two metrics. */
@Composable
fun DotKey(
    label: String,
    color: Color,
    modifier: Modifier = Modifier,
) {
    val colors = PaceTheme.colors
    Row(modifier, verticalAlignment = Alignment.CenterVertically) {
        Canvas(Modifier.width(8.dp).height(8.dp)) {
            drawCircle(color = color, radius = size.minDimension / 2)
        }
        Spacer(Modifier.width(6.dp))
        Text(text = label, style = TextStyle(fontSize = 10.5.sp), color = colors.textDim)
    }
}
