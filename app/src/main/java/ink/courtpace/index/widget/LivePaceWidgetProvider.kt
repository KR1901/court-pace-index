package ink.courtpace.index.widget

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.widget.RemoteViews
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import ink.courtpace.index.MainActivity
import ink.courtpace.index.R
import ink.courtpace.index.core.analytics.PaceAnalytics
import ink.courtpace.index.core.data.DatasetPolicy
import ink.courtpace.index.core.data.PaceData
import ink.courtpace.index.core.live.CachedLiveRating
import ink.courtpace.index.core.model.Metric
import ink.courtpace.index.data.BundledDataset
import ink.courtpace.index.data.DatasetUpdater
import ink.courtpace.index.data.LiveRatingStore
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

class LivePaceWidgetProvider : AppWidgetProvider() {
    override fun onUpdate(
        context: Context,
        appWidgetManager: AppWidgetManager,
        appWidgetIds: IntArray,
    ) {
        val placeholder = buildViews(context, summary = null)
        appWidgetIds.forEach { widgetId ->
            appWidgetManager.updateAppWidget(widgetId, placeholder)
        }
        refreshAll(context)
    }

    companion object {
        private const val REFRESH_WORK_NAME = "live-pace-widget-refresh"

        /** Queue I/O outside the main thread and AppWidgetProvider's short receiver window. */
        fun refreshAll(context: Context) {
            val appContext = context.applicationContext
            val manager = AppWidgetManager.getInstance(appContext)
            val component = ComponentName(appContext, LivePaceWidgetProvider::class.java)
            if (manager.getAppWidgetIds(component).isEmpty()) return
            val request = OneTimeWorkRequestBuilder<LivePaceWidgetRefreshWorker>().build()
            WorkManager.getInstance(appContext).enqueueUniqueWork(
                REFRESH_WORK_NAME,
                ExistingWorkPolicy.REPLACE,
                request,
            )
        }

        internal fun buildViews(
            context: Context,
            summary: WidgetSummary?,
        ): RemoteViews {
            val views = RemoteViews(context.packageName, R.layout.widget_live_pace)
            val launchIntent = Intent(context, MainActivity::class.java)
            val pendingIntent =
                PendingIntent.getActivity(
                    context,
                    0,
                    launchIntent,
                    PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
                )
            views.setOnClickPendingIntent(R.id.widget_root, pendingIntent)
            if (summary == null) {
                views.setTextViewText(R.id.widget_badge, "COURT PACE")
                views.setTextViewText(R.id.widget_primary, "Open Court Pace Index")
                views.setTextViewText(R.id.widget_secondary, "Tap to view CPI and surface speed rankings")
            } else {
                views.setTextViewText(R.id.widget_badge, summary.badge)
                views.setTextViewText(R.id.widget_primary, summary.primary)
                views.setTextViewText(R.id.widget_secondary, summary.secondary)
            }
            return views
        }

        internal suspend fun loadWidgetSummary(context: Context): WidgetSummary? =
            withContext(Dispatchers.IO) {
                val bundled = BundledDataset.load(context).dataset
                val cached = runCatching { DatasetUpdater(context).cached()?.dataset }.getOrNull()
                val data = PaceData(DatasetPolicy.choose(bundled, cached))
                val ratings = runCatching { LiveRatingStore(context).readAll() }.getOrDefault(emptyList())
                buildWidgetSummary(data, ratings)
            }
    }
}

@Suppress("ReturnCount")
internal fun buildWidgetSummary(
    data: PaceData,
    cachedRatings: List<CachedLiveRating>,
): WidgetSummary? {
    val baseline = data.dataset.speedBaseline
    val liveRatings =
        if (baseline == null) {
            emptyList()
        } else {
            cachedRatings
                .filter {
                    it.methodVersion == CachedLiveRating.CURRENT_METHOD_VERSION &&
                        it.season == baseline.season &&
                        it.baselineGenerated == baseline.generated &&
                        it.toAceRatingResultOrNull() != null &&
                        data.isLive(it.tournamentId, it.season)
                }.sortedByDescending { it.asOf }
        }
    val activeLive = liveRatings.firstOrNull()
    if (activeLive != null) {
        val tournamentName = data.tournament(activeLive.tournamentId)?.name ?: activeLive.tournamentId
        val formatted = PaceAnalytics.format(activeLive.speed, Metric.SPEED)
        val band = PaceAnalytics.speedBand(activeLive.speed).label
        return WidgetSummary(
            badge = "LIVE · ${activeLive.season}",
            primary = "$tournamentName · $formatted SPD",
            secondary = "$band · ${activeLive.matches} matches completed",
        )
    }
    // The metadata season can advance before a new CPI source snapshot exists.
    // Keep the widget useful by showing the newest season with actual CPI readings.
    val season =
        data.seasons.lastOrNull { candidate ->
            data.entries(candidate, Metric.CPI).isNotEmpty()
        } ?: data.latestSeason
    val ranking = PaceAnalytics.ranking(data, season, Metric.CPI)
    val fastest = ranking.firstOrNull() ?: return null
    val slowest = ranking.lastOrNull()
    val secondary =
        if (slowest != null && slowest.tournament.id != fastest.tournament.id) {
            "Slowest: ${slowest.tournament.name} (${PaceAnalytics.format(slowest.value, Metric.CPI)})"
        } else {
            "${ranking.size} Hawk-Eye readings"
        }
    return WidgetSummary(
        badge = "CPI · $season",
        primary = "Fastest: ${fastest.tournament.name} (${PaceAnalytics.format(fastest.value, Metric.CPI)})",
        secondary = secondary,
    )
}

class LivePaceWidgetRefreshWorker(
    appContext: Context,
    params: WorkerParameters,
) : CoroutineWorker(appContext, params) {
    override suspend fun doWork(): Result =
        try {
            val manager = AppWidgetManager.getInstance(applicationContext)
            val component = ComponentName(applicationContext, LivePaceWidgetProvider::class.java)
            val widgetIds = manager.getAppWidgetIds(component)
            if (widgetIds.isNotEmpty()) {
                val summary = LivePaceWidgetProvider.loadWidgetSummary(applicationContext)
                val views = LivePaceWidgetProvider.buildViews(applicationContext, summary)
                widgetIds.forEach { manager.updateAppWidget(it, views) }
            }
            Result.success()
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (_: Exception) {
            Result.retry()
        }
}

internal data class WidgetSummary(
    val badge: String,
    val primary: String,
    val secondary: String,
)
