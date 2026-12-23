package ink.courtpace.index.ui.screens

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.asPaddingValues
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBars
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ink.courtpace.index.core.analytics.PaceAnalytics
import ink.courtpace.index.core.data.PaceData
import ink.courtpace.index.core.model.Metric
import ink.courtpace.index.core.model.PaceCategory
import ink.courtpace.index.core.model.SpeedBand
import ink.courtpace.index.ui.glass.GlassNote
import ink.courtpace.index.ui.glass.GlassSurface
import ink.courtpace.index.ui.glass.HairLine
import ink.courtpace.index.ui.glass.LocalTabBarInset
import ink.courtpace.index.ui.glass.SectionLabel
import ink.courtpace.index.ui.glass.StatRow
import ink.courtpace.index.ui.theme.PaceTheme
import ink.courtpace.index.ui.theme.accentFor
import ink.courtpace.index.ui.theme.accentForBand
import ink.courtpace.index.ui.theme.readableAccent

@Suppress("CyclomaticComplexMethod")
@Composable
fun MethodScreen(
    data: PaceData,
    onBack: (() -> Unit)? = null,
) {
    val colors = PaceTheme.colors
    val scrollState = rememberScrollState()
    val statusTop = WindowInsets.statusBars.asPaddingValues().calculateTopPadding()
    Column(
        Modifier
            .fillMaxWidth()
            // The inset lives inside the scroll content, not on the viewport: otherwise the
            // viewport stops at the status bar and nothing can ever scroll under it.
            .verticalScroll(scrollState)
            .padding(horizontal = 20.dp),
    ) {
        Spacer(Modifier.height(statusTop + 14.dp))
        if (onBack != null) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Box(
                    Modifier
                        .size(48.dp)
                        .clickable(onClickLabel = "Back", role = Role.Button) { onBack() },
                    contentAlignment = Alignment.CenterStart,
                ) {
                    Box(
                        Modifier
                            .size(40.dp)
                            .clip(CircleShape)
                            .background(Color.White.copy(alpha = if (colors.isDark) 0.09f else 0.6f), CircleShape),
                        contentAlignment = Alignment.Center,
                    ) {
                        Text(
                            text = "‹",
                            style = TextStyle(fontSize = 24.sp, fontWeight = FontWeight.Medium),
                            color = colors.text,
                        )
                    }
                }
                Spacer(Modifier.width(8.dp))
                ScreenTitle("Method & sources")
            }
        } else {
            ScreenTitle("Method & sources")
        }
        Text(
            text = "Court Pace pairs Hawk-Eye court-bounce readings with match-statistics-based speed estimates.",
            style = TextStyle(fontSize = 13.sp, lineHeight = 18.sp),
            color = colors.textDim,
        )
        Expandable("About these measurements") {
            Text(
                text =
                    "The ATP does not publish a downloadable court pace feed. What exists publicly is two " +
                        "different kinds of measurement, made by different people for different reasons. This app " +
                        "carries both and shows where they part company.",
                style = TextStyle(fontSize = 13.5.sp, lineHeight = 20.sp),
                color = colors.textDim,
            )
        }

        Spacer(Modifier.height(22.dp))
        MethodCard("1 · Court Pace Index", accentFor(PaceCategory.MEDIUM)) {
            Text(
                text =
                    "A physical reading of the bounce, derived from Hawk-Eye tracking on the show " +
                        "courts. Friction takes pace off the ball horizontally; restitution decides how high " +
                        "it comes back. The published combination is:",
                style = TextStyle(fontSize = 13.sp, lineHeight = 19.sp),
                color = colors.textDim,
            )
            Spacer(Modifier.height(10.dp))
            FormulaBox("CPI = 100(1 − μ) + 150(0.81 − e)")
            Spacer(Modifier.height(10.dp))
            Text(
                text =
                    "μ is the coefficient of friction, e the coefficient of restitution, 0.81 the mean " +
                        "restitution across all surfaces and 150 a pace-perception constant. Higher means " +
                        "faster: less grip, or a lower bounce.",
                style = TextStyle(fontSize = 13.sp, lineHeight = 19.sp),
                color = colors.textDim,
            )
            Spacer(Modifier.height(10.dp))
            Text(
                text =
                    "It is measured on a handful of show courts, only where Hawk-Eye is installed, so " +
                        "outer courts and qualifying carry no reading. It also drifts upward through a " +
                        "tournament as shoe rubber wears the grit off the surface.",
                style = TextStyle(fontSize = 13.sp, lineHeight = 19.sp),
                color = colors.textDim,
            )
        }

        Spacer(Modifier.height(14.dp))
        MethodCard("2 · Surface speed", accentForBand(SpeedBand.MEDIUM)) {
            Text(
                text =
                    "A behavioural reading. Count the aces at an event, adjust for which servers and " +
                        "which returners were actually on court, and compare with what those same players " +
                        "would have produced on a tour-average surface. 1.00 is the season mean; " +
                        "individual event ratings can fall outside any illustrative range.",
                style = TextStyle(fontSize = 13.sp, lineHeight = 19.sp),
                color = colors.textDim,
            )
            Spacer(Modifier.height(10.dp))
            Text(
                text =
                    "Historical CALC is an as-of-event estimate. Only source editions with verified " +
                        "actual ATP Results Archive periods ending no later than the target event start can train " +
                        "player profiles or the season-normalisation anchor. The target event never trains itself; " +
                        "overlapping and scheduled-only editions are excluded, and its own valid completed matches " +
                        "form the observed sample. A target with no eligible prior anchor is not rated. This differs " +
                        "from retrospective full-season leave-one-event-out (LOEO), which can use later same-season " +
                        "tournaments and is a research comparison only, not production CALC. " +
                        "Qualified server and returner rates use at least three matches per surface bucket and " +
                        "are shrunk toward the season's surface-wide rate with a 150-service-point prior before " +
                        "the neutral blend: clay one third, hard/grass two thirds. If only one surface qualifies, " +
                        "that rate is used. A returner without a qualified surface profile uses a pooled " +
                        "ace-concession rate shrunk toward the tour-wide average with the same prior. Positive " +
                        "expected-ace counts below 0.5 are floored at 0.5. The event score is the equal-weight " +
                        "mean of actual/expected ace ratios, then divided by the eligible completed-event " +
                        "anchor; 1.00 is the anchor reference. Live " +
                        "baselines exclude active tournament matches when a fresh event manifest is available; " +
                        "if that manifest is stale or unavailable, the previous completed season is used. " +
                        "Live low-sample profiles use the same 150-service-point prior. A CALC point estimate is " +
                        "shown when at least one server side can be adjusted; events with fewer than 20 adjusted " +
                        "server sides remain ranked but are labelled small-sample. The season anchor preferentially " +
                        "uses events with at least 20 adjusted sides. Each standard reading includes a conditional " +
                        "95% match-cluster interval when at least five matches are available: whole matches are " +
                        "resampled, while fitted player profiles and the season normaliser are fixed. It is event-" +
                        "sampling uncertainty, not total model uncertainty. The 1.00 scale is a relative behavioural " +
                        "measure, not an absolute physical court-speed measurement.",
                style = TextStyle(fontSize = 13.sp, lineHeight = 19.sp),
                color = colors.textDim,
            )
            Spacer(Modifier.height(10.dp))
            Text(
                text =
                    "Because it is behavioural it absorbs everything else that changed — heat, humidity, " +
                        "wind, altitude, the balls — not just the paint. It covers every tour-level event, but " +
                        "it needs matches to have been played, so small draws are noisy.",
                style = TextStyle(fontSize = 13.sp, lineHeight = 19.sp),
                color = colors.textDim,
            )
        }

        Spacer(Modifier.height(14.dp))
        MethodCard("3 · Archive coverage and event formats", colors.accent) {
            Text(
                text =
                    "The computed match-archive series reaches back to 1991, wherever completed matches, " +
                        "valid serve statistics, eligible player profiles and an official event period support " +
                        "a calculation. These are gates, not gaps to be filled by estimates: the app does not " +
                        "invent a CALC value when the evidence is insufficient. If a published Tennis Abstract " +
                        "rating exists for that event, it remains available as a clearly labelled fallback.",
                style = TextStyle(fontSize = 13.sp, lineHeight = 19.sp),
                color = colors.textDim,
            )
            Spacer(Modifier.height(10.dp))
            Text(
                text =
                    "For the current season, match data prefers the TennisMyLife ATP Match Database. " +
                        "Verified official ATP Results Archive event periods determine which completed " +
                        "source editions are old enough to train a target's profiles and season anchor. " +
                        "This uses the full official event period rather than an arbitrary quarantine window.",
                style = TextStyle(fontSize = 13.sp, lineHeight = 19.sp),
                color = colors.textDim,
            )
            Spacer(Modifier.height(10.dp))
            Text(
                text =
                    "In 2026, Davis Cup qualifiers and group ties and the Final 8 are separate target " +
                        "readings. Their validated match data can produce event ratings, but Davis Cup is " +
                        "kept out of standard ATP player-profile fitting and the standard ATP season anchor.",
                style = TextStyle(fontSize = 13.sp, lineHeight = 19.sp),
                color = colors.textDim,
            )
            Spacer(Modifier.height(10.dp))
            Text(
                text =
                    "The completed 2026 Next Gen ATP Finals is also included as a separate CALC target, " +
                        "based on all 15 completed matches. Its short-set, no-ad format is excluded from " +
                        "standard ATP player profiles and the standard season anchor; its format-specific " +
                        "rating is uncapped and should not be read as a standard-format event rating.",
                style = TextStyle(fontSize = 13.sp, lineHeight = 19.sp),
                color = colors.textDim,
            )
        }

        Spacer(Modifier.height(14.dp))
        MethodCard("4 · Why they disagree", colors.accent) {
            Text(
                text =
                    "One measures the surface; the other measures the tennis. A court can be physically " +
                        "slow and still give up aces if the air is thin or the balls fly. The app puts both on a " +
                        "percentile scale within the same season and shows the distance between them, because " +
                        "that distance is the interesting part — it is where altitude, indoor air and ball " +
                        "choice show up.",
                style = TextStyle(fontSize = 13.sp, lineHeight = 19.sp),
                color = colors.textDim,
            )
        }

        Spacer(Modifier.height(22.dp))
        SectionLabel("Bands")
        Spacer(Modifier.height(10.dp))
        GlassSurface(
            modifier = Modifier.fillMaxWidth(),
            shape = RoundedCornerShape(26.dp),
            contentPadding = PaddingValues(18.dp),
        ) {
            PaceCategory.entries.forEach { category ->
                val bandAccent = accentFor(category)
                Row(
                    Modifier.fillMaxWidth().padding(vertical = 5.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Box(
                        Modifier
                            .clip(RoundedCornerShape(8.dp))
                            .background(bandAccent.copy(alpha = if (colors.isDark) 0.20f else 0.13f))
                            .padding(horizontal = 8.dp, vertical = 3.dp),
                    ) {
                        Text(
                            text = category.label,
                            style = TextStyle(fontSize = 11.5.sp, fontWeight = FontWeight.SemiBold),
                            color = colors.readableAccent(bandAccent),
                        )
                    }
                    Spacer(Modifier.weight(1f))
                    Text(
                        text = if (category == PaceCategory.FAST) "45+" else "${category.lower.toInt()}–${category.upper.toInt()}",
                        style =
                            TextStyle(
                                fontSize = 12.5.sp,
                                fontWeight = FontWeight.SemiBold,
                                fontFeatureSettings = "tnum",
                            ),
                        color = colors.text,
                    )
                }
            }
            Spacer(Modifier.height(10.dp))
            HairLine()
            Spacer(Modifier.height(10.dp))
            Text(
                text =
                    "CPI bands follow the ITF pace categories. The speed bands are ours: the ace-based " +
                        "scale is sliced evenly around its 1.00 average.",
                style = TextStyle(fontSize = 11.5.sp, lineHeight = 17.sp),
                color = colors.textFaint,
            )
            Spacer(Modifier.height(8.dp))
            SpeedBand.entries.forEach { band ->
                val bandAccent = accentForBand(band)
                Row(
                    Modifier.fillMaxWidth().padding(vertical = 4.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Box(
                        Modifier
                            .clip(RoundedCornerShape(8.dp))
                            .background(bandAccent.copy(alpha = if (colors.isDark) 0.20f else 0.13f))
                            .padding(horizontal = 8.dp, vertical = 2.5.dp),
                    ) {
                        Text(
                            text = band.label,
                            style = TextStyle(fontSize = 11.sp, fontWeight = FontWeight.SemiBold),
                            color = colors.readableAccent(bandAccent),
                        )
                    }
                    Spacer(Modifier.weight(1f))
                    Text(
                        text =
                            when (band) {
                                SpeedBand.VERY_SLOW -> "< 0.75"
                                SpeedBand.SLOW -> "0.75–0.92"
                                SpeedBand.MEDIUM -> "0.92–1.08"
                                SpeedBand.FAST -> "1.08–1.25"
                                SpeedBand.VERY_FAST -> "1.25+"
                            },
                        style =
                            TextStyle(
                                fontSize = 12.sp,
                                fontWeight = FontWeight.Medium,
                                fontFeatureSettings = "tnum",
                            ),
                        color = colors.text,
                    )
                }
            }
        }

        Spacer(Modifier.height(22.dp))
        SectionLabel("Data")
        Spacer(Modifier.height(10.dp))
        GlassSurface(
            modifier = Modifier.fillMaxWidth(),
            shape = RoundedCornerShape(26.dp),
            contentPadding = PaddingValues(18.dp),
        ) {
            StatRow("Dataset built", data.dataset.meta.generated)
            HairLine()
            StatRow("Events", data.tournaments.size.toString())
            HairLine()
            StatRow("CPI coverage", PaceAnalytics.coverage(data, Metric.CPI))
            HairLine()
            StatRow("Speed coverage", PaceAnalytics.coverage(data, Metric.SPEED))
            HairLine()
            StatRow("Events with both in ${data.latestSeason}", PaceAnalytics.divergences(data, data.latestSeason).size.toString())
        }

        Spacer(Modifier.height(14.dp))
        data.dataset.meta.sources.forEach { source ->
            GlassSurface(
                modifier = Modifier.fillMaxWidth().padding(bottom = 10.dp),
                shape = RoundedCornerShape(24.dp),
                contentPadding = PaddingValues(0.dp),
            ) {
                Row(Modifier.fillMaxWidth().height(IntrinsicSize.Min)) {
                    Box(
                        Modifier
                            .width(4.dp)
                            .fillMaxHeight()
                            .background(colors.accent),
                    )
                    Column(Modifier.weight(1f).padding(16.dp)) {
                        Text(
                            text = source.name,
                            style = TextStyle(fontSize = 13.5.sp, fontWeight = FontWeight.SemiBold),
                            color = colors.text,
                        )
                        Spacer(Modifier.height(5.dp))
                        Text(
                            text = source.detail,
                            style = TextStyle(fontSize = 12.sp, lineHeight = 17.sp),
                            color = colors.textDim,
                        )
                        Spacer(Modifier.height(6.dp))
                        Text(
                            text = source.url,
                            style = TextStyle(fontSize = 11.sp, fontWeight = FontWeight.Medium),
                            color = colors.readableAccent(),
                        )
                    }
                }
            }
        }

        Spacer(Modifier.height(8.dp))
        SectionLabel("Known gaps")
        Spacer(Modifier.height(10.dp))
        val gaps =
            buildList {
                add("COVID seasons" to "Events cancelled in 2020 and 2021 have no reading for those editions.")
                add("Show courts only" to "CPI covers the courts with Hawk-Eye, so early rounds on outer courts are unmeasured.")
                if (data.reading("rolandgarros", data.latestSeason, Metric.SPEED) == null) {
                    add(
                        "Roland Garros ${data.latestSeason}" to
                            "No ace-based speed reading for the event in the current season's list.",
                    )
                }
                add("Grand Slam history" to "CPI history for the majors is thin before 2016; the ace-based rating goes back to 1991.")
                add("No altitude field" to "Altitude is stored for a few venues only, and neither metric adjusts for it.")
            }
        GlassSurface(
            modifier = Modifier.fillMaxWidth(),
            shape = RoundedCornerShape(26.dp),
            contentPadding = PaddingValues(horizontal = 18.dp, vertical = 10.dp),
        ) {
            gaps.forEachIndexed { index, (title, body) ->
                GapRow(title, body)
                if (index < gaps.lastIndex) HairLine()
            }
        }

        Spacer(Modifier.height(16.dp))
        GlassNote(
            "Historical CALC uses the public ATP match archive compiled by Jeff Sackmann " +
                "(CC BY-NC-SA 4.0); current-season match data prefers the TennisMyLife ATP Match Database. " +
                "Both feed the calibrated server/returner odds-ratio method and strict event chronology. " +
                "Where a matching Tennis Abstract rating exists, CALC is the primary ranking value and the " +
                "original TA figure is retained as a side-by-side reference. Where no supported CALC " +
                "calculation exists, the published TA value remains as a clearly labelled fallback. " +
                "The two estimates are different methods, so the app identifies them instead of silently " +
                "mixing their sources.",
        )
        Spacer(Modifier.height(12.dp))
        GlassNote(
            "Court Pace is an independent reader of public data. It is not affiliated with, endorsed by " +
                "or connected to the ATP or the ITF. CPI and Tennis Abstract values come from published " +
                "sources; CALC ratings are Court Pace's own estimates from match statistics, not " +
                "physical measurements.",
        )
        Spacer(Modifier.height(LocalTabBarInset.current))
    }
}

@Composable
private fun MethodCard(
    title: String,
    accent: Color,
    content: @Composable () -> Unit,
) {
    val colors = PaceTheme.colors
    GlassSurface(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(26.dp),
        contentPadding = PaddingValues(0.dp),
    ) {
        var expanded by rememberSaveable { mutableStateOf(false) }
        Row(Modifier.fillMaxWidth().height(IntrinsicSize.Min)) {
            Box(
                Modifier
                    .width(4.dp)
                    .fillMaxHeight()
                    .background(accent),
            )
            Column(Modifier.weight(1f).padding(horizontal = 16.dp, vertical = 14.dp)) {
                Row(
                    modifier =
                        Modifier
                            .fillMaxWidth()
                            .heightIn(min = 48.dp)
                            .clickable(role = Role.Button) { expanded = !expanded }
                            .semantics { stateDescription = if (expanded) "Expanded" else "Collapsed" }
                            .padding(vertical = 4.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Box(Modifier.size(7.dp).background(accent, CircleShape))
                    Spacer(Modifier.width(9.dp))
                    Text(
                        text = title,
                        style = TextStyle(fontSize = 14.5.sp, fontWeight = FontWeight.SemiBold),
                        color = colors.text,
                        modifier = Modifier.weight(1f),
                    )
                    Text(
                        text = if (expanded) "▴" else "▾",
                        color = colors.readableAccent(accent),
                    )
                }
                AnimatedVisibility(visible = expanded) {
                    Column {
                        Spacer(Modifier.height(10.dp))
                        content()
                    }
                }
            }
        }
    }
}

@Composable
private fun FormulaBox(text: String) {
    val colors = PaceTheme.colors
    Box(
        Modifier
            .fillMaxWidth()
            .background(
                Color.White.copy(alpha = if (colors.isDark) 0.06f else 0.55f),
                RoundedCornerShape(14.dp),
            ).padding(14.dp),
    ) {
        Text(
            text = text,
            style =
                TextStyle(
                    fontSize = 12.5.sp,
                    lineHeight = 19.sp,
                    fontWeight = FontWeight.Medium,
                    fontFeatureSettings = "tnum",
                ),
            color = colors.text,
        )
    }
}

@Composable
private fun GapRow(
    title: String,
    body: String,
) {
    val colors = PaceTheme.colors
    Row(Modifier.fillMaxWidth().padding(vertical = 8.dp), verticalAlignment = Alignment.Top) {
        Box(
            Modifier
                .padding(top = 6.dp)
                .size(5.dp)
                .background(colors.textFaint, CircleShape),
        )
        Spacer(Modifier.width(11.dp))
        Column(Modifier.weight(1f)) {
            Text(
                text = title,
                style = TextStyle(fontSize = 12.5.sp, fontWeight = FontWeight.SemiBold),
                color = colors.text,
            )
            Spacer(Modifier.height(2.dp))
            Text(
                text = body,
                style = TextStyle(fontSize = 12.sp, lineHeight = 17.sp),
                color = colors.textDim,
            )
        }
    }
}
