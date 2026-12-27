package ink.courtpace.index.data

import android.annotation.SuppressLint
import android.content.Context
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import org.json.JSONTokener
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.coroutines.resume

/**
 * Reads ATP pages after their JavaScript has run.
 *
 * The ATP CDN blocks ordinary HTTP clients for these pages, and the match-stat view injects its
 * numbers client-side. A device WebView is therefore the source of truth for both match links
 * and rendered stats.
 */
class AtpWebReader(
    private val context: Context,
) : PageSourceReader {
    private val main = Handler(Looper.getMainLooper())

    /**
     * Returns the live DOM snapshot, including href/data-href attributes, after it settles.
     *
     * A fixed 2.5-second delay sampled the ATP hub before its JavaScript populated the event and
     * match links. That empty snapshot triggered the old 96-ID guess. We now wait for the full DOM
     * to stop changing, scrolling as we do so to trigger any lazy-loaded result sections.
     */
    @Suppress("CyclomaticComplexMethod")
    @SuppressLint("SetJavaScriptEnabled")
    override suspend fun readPageSource(
        url: String,
        timeoutMs: Long,
    ): String? {
        if (!isAllowedAtpUrl(url)) return null
        return withTimeoutOrNull(timeoutMs) {
            withContext(Dispatchers.Main) {
                suspendCancellableCoroutine { continuation ->
                    val web = WebView(context.applicationContext)
                    var polling = false
                    val startedAt = SystemClock.elapsedRealtime()
                    val tracker =
                        PagePollTracker(
                            stablePollsRequired = STABLE_POLLS,
                            minimumWaitMs = PAGE_SOURCE_MIN_WAIT_MS,
                            blockedMarker = BLOCKED,
                        )

                    // Cancellation can arrive from a non-main dispatcher. Claim release
                    // immediately, then serialize all WebView operations on the main thread.
                    val releaseOnce =
                        ReleaseOnce { source ->
                            val cleanup =
                                Runnable {
                                    polling = false
                                    runCatching { web.stopLoading() }
                                    runCatching { web.destroy() }
                                    if (continuation.isActive) continuation.resume(source)
                                }
                            if (Looper.myLooper() == main.looper) {
                                cleanup.run()
                            } else {
                                main.post(cleanup)
                            }
                        }

                    fun poll() {
                        if (releaseOnce.isReleased || !polling) return
                        runCatching {
                            web.evaluateJavascript(PAGE_SOURCE_SCRIPT) { raw ->
                                if (releaseOnce.isReleased) return@evaluateJavascript
                                val source = decode(raw)
                                when (
                                    val decision =
                                        tracker.onSnapshot(
                                            source = source,
                                            elapsedMs = SystemClock.elapsedRealtime() - startedAt,
                                        )
                                ) {
                                    PagePollDecision.Continue -> {
                                        if (!releaseOnce.isReleased) {
                                            main.postDelayed({ poll() }, POLL_MS)
                                        }
                                    }

                                    is PagePollDecision.Release -> {
                                        releaseOnce.release(decision.source)
                                    }
                                }
                            }
                        }.onFailure { releaseOnce.release(null) }
                    }

                    fun startPolling() {
                        if (!polling && !releaseOnce.isReleased) {
                            polling = true
                            main.postDelayed({ poll() }, POLL_MS)
                        }
                    }

                    configureSettings(web)
                    web.webViewClient =
                        createWebViewClient {
                            startPolling()
                        }
                    continuation.invokeOnCancellation { releaseOnce.release(null) }
                    runCatching { web.loadUrl(url) }.onFailure { releaseOnce.release(null) }

                    // Some detached WebViews do not report onPageFinished; still start polling.
                    main.postDelayed({
                        if (!releaseOnce.isReleased && !polling) {
                            polling = true
                            poll()
                        }
                    }, POLL_MS * 2)
                }
            }
        }
    }

    @SuppressLint("SetJavaScriptEnabled")
    private fun configureSettings(web: WebView) {
        web.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            allowFileAccess = false
            allowContentAccess = false
            mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
            safeBrowsingEnabled = true
            userAgentString = USER_AGENT
        }
    }

    private fun createWebViewClient(onReadyToPoll: () -> Unit): WebViewClient =
        object : WebViewClient() {
            override fun shouldOverrideUrlLoading(
                view: WebView,
                request: WebResourceRequest,
            ): Boolean = !isAllowedAtpUrl(request.url?.toString())

            override fun onPageFinished(
                view: WebView,
                loaded: String,
            ) {
                onReadyToPoll()
            }
        }

    /** evaluateJavascript hands back a JSON string literal; unwrap it. */
    private fun decode(raw: String?): String? {
        if (raw == null || raw == "null") return null
        return runCatching { JSONTokener(raw).nextValue() as? String }.getOrNull()
    }

    companion object {
        const val BLOCKED = "have been blocked"
        const val POLL_MS = 400L
        const val STABLE_POLLS = 4
        const val PAGE_SOURCE_TIMEOUT_MS = 45_000L
        const val PAGE_SOURCE_MIN_WAIT_MS = 8_000L

        internal fun isAllowedAtpUrl(rawUrl: String?): Boolean {
            val parsed = rawUrl?.toHttpUrlOrNull()
            val host = parsed?.host
            return parsed?.scheme == "https" &&
                (host == "atptour.com" || host?.endsWith(".atptour.com") == true)
        }

        private val PAGE_SOURCE_SCRIPT =
            """
            (function() {
              if (document.body) {
                window.scrollTo(0, document.body.scrollHeight);
              }
              var root = document.documentElement;
              var markup = root ? root.outerHTML : '';
              var separator = String.fromCharCode(10);
              var links = Array.from(document.querySelectorAll('a')).map(function(a) {
                return [
                  a.href || '',
                  a.getAttribute('href') || '',
                  a.getAttribute('data-href') || '',
                  a.getAttribute('data-url') || ''
                ].join(' ');
              }).join(separator);
              return markup + separator + links;
            })()
            """.trimIndent()

        const val USER_AGENT =
            "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) " +
                "Chrome/124.0 Mobile Safari/537.36"
    }
}
