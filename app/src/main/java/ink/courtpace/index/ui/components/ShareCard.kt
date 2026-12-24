@file:Suppress("MagicNumber")

package ink.courtpace.index.ui.components

import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.RectF
import android.graphics.Shader
import android.graphics.Typeface
import androidx.core.content.FileProvider
import ink.courtpace.index.core.analytics.PaceAnalytics
import ink.courtpace.index.core.h2h.H2HAnalytics
import ink.courtpace.index.core.h2h.H2HComparison
import ink.courtpace.index.core.model.Metric
import ink.courtpace.index.core.model.Tournament
import java.io.File
import java.io.FileOutputStream

private const val CARD_WIDTH = 1080
private const val CARD_HEIGHT = 640
private const val SHARED_CARDS_DIR = "shared_cards"

internal fun shareText(
    context: Context,
    subject: String,
    body: String,
) {
    val intent =
        Intent(Intent.ACTION_SEND).apply {
            type = "text/plain"
            putExtra(Intent.EXTRA_SUBJECT, subject)
            putExtra(Intent.EXTRA_TEXT, body)
        }
    context.startActivity(Intent.createChooser(intent, subject))
}

internal fun shareTournamentCard(
    context: Context,
    tournament: Tournament,
    season: Int,
    cpi: Double?,
    cpiSeason: Int?,
    speed: Double?,
    speedSource: String?,
) {
    val subject = "${tournament.name} ($season) · Court Pace Index"
    val fallbackText =
        formatTournamentShareSummary(
            tournament = tournament,
            season = season,
            cpi = cpi,
            cpiSeason = cpiSeason,
            speed = speed,
            speedSource = speedSource,
        )
    val bitmap =
        runCatching {
            renderTournamentShareBitmap(
                tournament = tournament,
                season = season,
                cpi = cpi,
                cpiSeason = cpiSeason,
                speed = speed,
                speedSource = speedSource,
            )
        }.getOrNull()
    if (bitmap == null || !sharePngWithText(context, bitmap, "tournament_${tournament.id}_$season.png", subject, fallbackText)) {
        shareText(context, subject, fallbackText)
    }
}

internal fun shareH2HCard(
    context: Context,
    comparison: H2HComparison,
) {
    val p1 = comparison.player1.player
    val p2 = comparison.player2.player
    val subject = "${p1.name} vs ${p2.name} · H2H"
    val fallbackText = formatH2HShareSummary(comparison)
    val bitmap = runCatching { renderH2HShareBitmap(comparison) }.getOrNull()
    if (bitmap == null || !sharePngWithText(context, bitmap, "h2h_${p1.id}_${p2.id}.png", subject, fallbackText)) {
        shareText(context, subject, fallbackText)
    }
}

private fun sharePngWithText(
    context: Context,
    bitmap: Bitmap,
    fileName: String,
    subject: String,
    fallbackText: String,
): Boolean =
    runCatching {
        val dir = File(context.cacheDir, SHARED_CARDS_DIR).apply { mkdirs() }
        val file = File(dir, fileName)
        FileOutputStream(file).use { out ->
            check(bitmap.compress(Bitmap.CompressFormat.PNG, 100, out)) { "Could not encode the share card PNG." }
        }
        val uri = FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", file)
        val intent =
            Intent(Intent.ACTION_SEND).apply {
                type = "image/png"
                putExtra(Intent.EXTRA_SUBJECT, subject)
                putExtra(Intent.EXTRA_TEXT, fallbackText)
                putExtra(Intent.EXTRA_STREAM, uri)
                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            }
        context.startActivity(Intent.createChooser(intent, subject))
        true
    }.getOrDefault(false)

internal fun renderTournamentShareBitmap(
    tournament: Tournament,
    season: Int,
    cpi: Double?,
    cpiSeason: Int?,
    speed: Double?,
    speedSource: String?,
): Bitmap {
    val bitmap = Bitmap.createBitmap(CARD_WIDTH, CARD_HEIGHT, Bitmap.Config.ARGB_8888)
    val canvas = Canvas(bitmap)
    drawLiquidCardBackdrop(canvas, accentColor = 0xFF70D8B4.toInt())

    val labelPaint = textPaint(24f, 0xFF8CE5C4.toInt(), bold = true)
    val titlePaint = textPaint(58f, 0xFFF8FAFC.toInt(), bold = true)
    val subPaint = textPaint(28f, 0xFFCBD5E1.toInt(), bold = false)
    val metricLabelPaint = textPaint(24f, 0xFF94A3B8.toInt(), bold = true)
    val metricValuePaint = textPaint(76f, 0xFFF8FAFC.toInt(), bold = true)
    val footerPaint = textPaint(22f, 0xFF94A3B8.toInt(), bold = false)

    canvas.drawText("${tournament.level.label.uppercase()} · ${tournament.surfaceLabel.uppercase()}", 92f, 132f, labelPaint)
    canvas.drawText(tournament.name, 92f, 206f, titlePaint)
    val altSuffix = tournament.altitudeM?.let { " · $it m" }.orEmpty()
    canvas.drawText("${tournament.location} · ${tournament.setting}$altSuffix", 92f, 254f, subPaint)

    var colX = 92f
    if (cpi != null) {
        val cpiYear = cpiSeason ?: season
        canvas.drawText("CPI ($cpiYear)", colX, 344f, metricLabelPaint)
        canvas.drawText(PaceAnalytics.format(cpi, Metric.CPI), colX, 428f, metricValuePaint)
        canvas.drawText(PaceAnalytics.category(cpi).label, colX, 470f, subPaint)
        colX += 430f
    }
    if (speed != null) {
        val src =
            when (speedSource) {
                "live" -> "LIVE"
                "computed" -> "CALC"
                else -> "TA"
            }
        canvas.drawText("SURFACE SPEED ($season · $src)", colX, 344f, metricLabelPaint)
        canvas.drawText(PaceAnalytics.format(speed, Metric.SPEED), colX, 428f, metricValuePaint)
        canvas.drawText(PaceAnalytics.speedBand(speed).label, colX, 470f, subPaint)
    }

    canvas.drawText("Court Pace Index", 92f, 558f, footerPaint)
    return bitmap
}

internal fun renderH2HShareBitmap(comparison: H2HComparison): Bitmap {
    val bitmap = Bitmap.createBitmap(CARD_WIDTH, CARD_HEIGHT, Bitmap.Config.ARGB_8888)
    val canvas = Canvas(bitmap)
    drawLiquidCardBackdrop(canvas, accentColor = 0xFF70D8B4.toInt())

    val p1 = comparison.player1.player
    val p2 = comparison.player2.player
    val p1Wins = comparison.meetings.count { it.winnerId == p1.id }
    val p2Wins = comparison.meetings.count { it.winnerId == p2.id }
    val total = (p1Wins + p2Wins).coerceAtLeast(1)
    val p1Sets = H2HAnalytics.setRecord(playerId = p1.id, meetings = comparison.meetings)

    val labelPaint = textPaint(24f, 0xFF8CE5C4.toInt(), bold = true)
    val namePaint = textPaint(38f, 0xFFF8FAFC.toInt(), bold = true)
    val nameRightPaint = textPaint(38f, 0xFFF8FAFC.toInt(), bold = true).apply { textAlign = Paint.Align.RIGHT }
    val p1ScorePaint = textPaint(92f, 0xFF70D8B4.toInt(), bold = true)
    val p2ScorePaint = textPaint(92f, 0xFFA5B4FC.toInt(), bold = true).apply { textAlign = Paint.Align.RIGHT }
    val subPaint = textPaint(26f, 0xFFCBD5E1.toInt(), bold = false)
    val footerPaint = textPaint(22f, 0xFF94A3B8.toInt(), bold = false)

    canvas.drawText("HEAD-TO-HEAD · ${comparison.meetings.size} MEETINGS", 92f, 128f, labelPaint)
    canvas.drawText(p1.name, 92f, 194f, namePaint)
    canvas.drawText(p2.name, CARD_WIDTH - 92f, 194f, nameRightPaint)
    canvas.drawText(p1Wins.toString(), 92f, 298f, p1ScorePaint)
    canvas.drawText(p2Wins.toString(), CARD_WIDTH - 92f, 298f, p2ScorePaint)

    // Split bar
    val barLeft = 92f
    val barRight = CARD_WIDTH - 92f
    val barWidth = barRight - barLeft
    val p1Width = barWidth * (p1Wins.toFloat() / total.toFloat())
    val barTop = 334f
    val barBottom = 354f
    val p1BarPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = 0xFF70D8B4.toInt() }
    val p2BarPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = 0xFF818CF8.toInt() }
    canvas.drawRoundRect(RectF(barLeft, barTop, barRight, barBottom), 10f, 10f, p2BarPaint)
    if (p1Width > 0f) {
        canvas.drawRoundRect(RectF(barLeft, barTop, barLeft + p1Width, barBottom), 10f, 10f, p1BarPaint)
    }

    val setsLine =
        buildString {
            if (p1Sets.setsPlayed > 0) append("Sets ${p1Sets.setsWon}–${p1Sets.setsLost}")
            if (p1Sets.tiebreaksPlayed > 0) {
                if (isNotEmpty()) append(" · ")
                append("Tiebreaks ${p1Sets.tiebreaksWon}–${p1Sets.tiebreaksLost}")
            }
        }
    if (setsLine.isNotEmpty()) {
        canvas.drawText(setsLine, 92f, 418f, subPaint)
    }
    comparison.meetings.firstOrNull()?.let { latest ->
        val date = H2HAnalytics.formatDate(latest.date)
        canvas.drawText("Latest: ${latest.eventName} ($date) — ${latest.winnerName}", 92f, 466f, subPaint)
    }
    canvas.drawText("Court Pace Index", 92f, 558f, footerPaint)
    return bitmap
}

private fun drawLiquidCardBackdrop(
    canvas: Canvas,
    accentColor: Int,
) {
    val bgPaint =
        Paint(Paint.ANTI_ALIAS_FLAG).apply {
            shader =
                LinearGradient(
                    0f,
                    0f,
                    CARD_WIDTH.toFloat(),
                    CARD_HEIGHT.toFloat(),
                    intArrayOf(0xFF0B111E.toInt(), 0xFF132038.toInt(), 0xFF0E1729.toInt()),
                    null,
                    Shader.TileMode.CLAMP,
                )
        }
    canvas.drawRect(0f, 0f, CARD_WIDTH.toFloat(), CARD_HEIGHT.toFloat(), bgPaint)

    val cardRect = RectF(44f, 44f, CARD_WIDTH - 44f, CARD_HEIGHT - 44f)
    val glassPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = 0x1AFFFFFF }
    val borderPaint =
        Paint(Paint.ANTI_ALIAS_FLAG).apply {
            style = Paint.Style.STROKE
            strokeWidth = 2f
            color = 0x33FFFFFF
        }
    canvas.drawRoundRect(cardRect, 42f, 42f, glassPaint)
    canvas.drawRoundRect(cardRect, 42f, 42f, borderPaint)

    val accentStripe = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = accentColor }
    canvas.drawRoundRect(RectF(56f, 88f, 68f, CARD_HEIGHT - 88f), 6f, 6f, accentStripe)
}

private fun textPaint(
    size: Float,
    color: Int,
    bold: Boolean,
): Paint =
    Paint(Paint.ANTI_ALIAS_FLAG).apply {
        textSize = size
        this.color = color
        typeface = if (bold) Typeface.DEFAULT_BOLD else Typeface.DEFAULT
    }

internal fun formatTournamentShareSummary(
    tournament: Tournament,
    season: Int,
    cpi: Double?,
    cpiSeason: Int?,
    speed: Double?,
    speedSource: String?,
): String =
    buildString {
        appendLine("${tournament.name} ($season)")
        appendLine("${tournament.level.label} · ${tournament.surfaceLabel} · ${tournament.location} · ${tournament.setting}")
        tournament.altitudeM?.let { appendLine("Altitude: $it m") }
        cpi?.let {
            val yearTag = cpiSeason?.let { y -> " ($y)" } ?: ""
            appendLine("CPI$yearTag: ${PaceAnalytics.format(it, Metric.CPI)} — ${PaceAnalytics.category(it).label}")
        }
        speed?.let {
            val src =
                when (speedSource) {
                    "live" -> "LIVE"
                    "computed" -> "CALC"
                    else -> "TA"
                }
            appendLine("Surface Speed ($season): ${PaceAnalytics.format(it, Metric.SPEED)} ($src) — ${PaceAnalytics.speedBand(it).label}")
        }
        append("Shared from Court Pace Index")
    }

internal fun formatH2HShareSummary(comparison: H2HComparison): String {
    val p1 = comparison.player1.player
    val p2 = comparison.player2.player
    val p1Wins = comparison.meetings.count { it.winnerId == p1.id }
    val p2Wins = comparison.meetings.count { it.winnerId == p2.id }
    val p1Sets = H2HAnalytics.setRecord(playerId = p1.id, meetings = comparison.meetings)
    val latest = comparison.meetings.firstOrNull()
    return buildString {
        appendLine("${p1.name} vs ${p2.name} — Head-to-Head")
        appendLine("Match record: $p1Wins–$p2Wins (${comparison.meetings.size} meetings)")
        if (p1Sets.setsPlayed > 0) {
            appendLine("Sets: ${p1Sets.setsWon}–${p1Sets.setsLost}")
        }
        if (p1Sets.tiebreaksPlayed > 0) {
            appendLine("Tiebreaks: ${p1Sets.tiebreaksWon}–${p1Sets.tiebreaksLost}")
        }
        latest?.let { match ->
            val date = H2HAnalytics.formatDate(match.date)
            val score = match.score?.trim().orEmpty()
            appendLine("Latest: ${match.eventName} ($date) — ${match.winnerName} def. ${match.loserName} $score".trim())
        }
        append("Shared from Court Pace Index")
    }
}
