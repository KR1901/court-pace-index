@file:Suppress("MagicNumber")

package ink.courtpace.index.ui.screens

import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ink.courtpace.index.core.h2h.H2HMatch
import ink.courtpace.index.ui.theme.PaceColors
import ink.courtpace.index.ui.theme.PaceTheme
import java.util.Locale

internal enum class H2HRecordTab {
    CAREER,
    YTD,
}

internal enum class H2HMeetingFilter(
    val label: String,
) {
    ALL("All"),
    SLAMS("Slams"),
    FINALS("Finals"),
    HARD("Hard"),
    CLAY("Clay"),
    GRASS("Grass"),
    ;

    fun matches(match: H2HMatch): Boolean {
        val surface = match.surface?.lowercase(Locale.ROOT)
        val round = match.round?.uppercase(Locale.ROOT)
        val level = match.level?.uppercase(Locale.ROOT)
        return when (this) {
            ALL -> true
            SLAMS -> level == "G"
            FINALS -> round == "F" || round == "FINAL"
            HARD -> surface == "hard"
            CLAY -> surface == "clay"
            GRASS -> surface == "grass"
        }
    }
}

@Immutable
internal data class H2HVisualTokens(
    val p1Text: Color,
    val p1Bar: Color,
    val p1Soft: Color,
    val p2Text: Color,
    val p2Bar: Color,
    val p2Soft: Color,
    val hardTint: Color,
    val hardSoft: Color,
    val clayTint: Color,
    val claySoft: Color,
    val grassTint: Color,
    val grassSoft: Color,
    val slamTint: Color,
    val slamSoft: Color,
    val finalTint: Color,
    val finalSoft: Color,
    val chipBg: Color,
    val chipBorder: Color,
    val trackBg: Color,
)

internal fun h2hTokens(colors: PaceColors): H2HVisualTokens =
    if (colors.isDark) {
        H2HVisualTokens(
            p1Text = Color(0xFF7FE0C0),
            p1Bar = Color(0xFF6CD8B4),
            p1Soft = Color(0xFF7FE0C0).copy(alpha = 0.18f),
            p2Text = Color(0xFF76B9F5),
            p2Bar = Color(0xFF5AA8EC),
            p2Soft = Color(0xFF5AA8EC).copy(alpha = 0.18f),
            hardTint = Color(0xFF76B9F5),
            hardSoft = Color(0xFF3E92D8).copy(alpha = 0.22f),
            clayTint = Color(0xFFF39C6E),
            claySoft = Color(0xFFE07A48).copy(alpha = 0.22f),
            grassTint = Color(0xFF72D19D),
            grassSoft = Color(0xFF4FB07C).copy(alpha = 0.22f),
            slamTint = Color(0xFFB1A5FF),
            slamSoft = Color(0xFF8B7BFF).copy(alpha = 0.22f),
            finalTint = Color(0xFFF2C46D),
            finalSoft = Color(0xFFD8A03C).copy(alpha = 0.22f),
            chipBg = Color.White.copy(alpha = 0.07f),
            chipBorder = Color.White.copy(alpha = 0.14f),
            trackBg = Color.White.copy(alpha = 0.10f),
        )
    } else {
        H2HVisualTokens(
            p1Text = Color(0xFF168A64),
            p1Bar = Color(0xFF2DB688),
            p1Soft = Color(0xFF168A64).copy(alpha = 0.14f),
            p2Text = Color(0xFF2B78C5),
            p2Bar = Color(0xFF3E92D8),
            p2Soft = Color(0xFF2B78C5).copy(alpha = 0.14f),
            hardTint = Color(0xFF2B78C5),
            hardSoft = Color(0xFF3E92D8).copy(alpha = 0.14f),
            clayTint = Color(0xFFC85E2B),
            claySoft = Color(0xFFE07A48).copy(alpha = 0.15f),
            grassTint = Color(0xFF248655),
            grassSoft = Color(0xFF4FB07C).copy(alpha = 0.15f),
            slamTint = Color(0xFF735CE6),
            slamSoft = Color(0xFF8B7BFF).copy(alpha = 0.15f),
            finalTint = Color(0xFFB67612),
            finalSoft = Color(0xFFD8A03C).copy(alpha = 0.17f),
            chipBg = Color.White.copy(alpha = 0.62f),
            chipBorder = Color.White.copy(alpha = 0.90f),
            trackBg = Color(0xFF0F172A).copy(alpha = 0.07f),
        )
    }

@Composable
internal fun SplitRatioBar(
    firstValue: Double,
    secondValue: Double,
    height: Dp = 8.dp,
    modifier: Modifier = Modifier,
) {
    val tokens = h2hTokens(PaceTheme.colors)
    val total = firstValue + secondValue
    val targetFraction =
        if (total > 0.0) {
            (firstValue / total).toFloat().coerceIn(0f, 1f)
        } else {
            0f
        }
    val animatedFirst by animateFloatAsState(
        targetValue = targetFraction,
        animationSpec = spring(dampingRatio = 0.85f, stiffness = Spring.StiffnessLow),
        label = "splitRatio",
    )
    Row(
        modifier =
            modifier
                .fillMaxWidth()
                .height(height)
                .clip(CircleShape)
                .background(tokens.trackBg),
        horizontalArrangement = Arrangement.spacedBy(2.dp),
    ) {
        if (total > 0.0) {
            if (animatedFirst > 0.001f) {
                Box(
                    modifier =
                        Modifier
                            .weight(animatedFirst)
                            .fillMaxHeight()
                            .background(
                                color = tokens.p1Bar,
                                shape = RoundedCornerShape(topStart = 99.dp, bottomStart = 99.dp),
                            ),
                )
            }
            val secondWeight = (1f - animatedFirst).coerceAtLeast(0f)
            if (secondWeight > 0.001f) {
                Box(
                    modifier =
                        Modifier
                            .weight(secondWeight)
                            .fillMaxHeight()
                            .background(
                                color = tokens.p2Bar,
                                shape = RoundedCornerShape(topEnd = 99.dp, bottomEnd = 99.dp),
                            ),
                )
            }
        }
    }
}

@Composable
internal fun ComparisonStatRow(
    leftText: String,
    label: String,
    rightText: String,
    leftValue: Double?,
    rightValue: Double?,
    modifier: Modifier = Modifier,
) {
    val colors = PaceTheme.colors
    val tokens = h2hTokens(colors)
    val firstLeads = leftValue != null && rightValue != null && leftValue > rightValue
    val secondLeads = leftValue != null && rightValue != null && rightValue > leftValue
    val leftWeight = leftValue?.coerceAtLeast(0.0) ?: 0.0
    val rightWeight = rightValue?.coerceAtLeast(0.0) ?: 0.0

    Column(
        modifier = modifier.fillMaxWidth(),
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Text(
                text = leftText,
                modifier = Modifier.weight(1f),
                style =
                    TextStyle(
                        fontSize = 13.sp,
                        fontWeight = if (firstLeads) FontWeight.Bold else FontWeight.SemiBold,
                        fontFeatureSettings = "tnum",
                    ),
                color = if (firstLeads) tokens.p1Text else colors.textDim,
            )
            Text(
                text = label.uppercase(Locale.ROOT),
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
                text = rightText,
                modifier = Modifier.weight(1f),
                style =
                    TextStyle(
                        fontSize = 13.sp,
                        fontWeight = if (secondLeads) FontWeight.Bold else FontWeight.SemiBold,
                        fontFeatureSettings = "tnum",
                    ),
                color = if (secondLeads) tokens.p2Text else colors.textDim,
                textAlign = TextAlign.End,
            )
        }
        SplitRatioBar(
            firstValue = leftWeight,
            secondValue = rightWeight,
            height = 4.dp,
        )
    }
}
