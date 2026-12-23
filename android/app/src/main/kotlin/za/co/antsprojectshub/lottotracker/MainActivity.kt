package za.co.antsprojectshub.lottotracker

import android.Manifest
import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.pm.PackageManager
import android.net.ConnectivityManager
import android.os.Build
import android.os.Bundle
import android.view.Menu
import android.view.MenuItem
import android.webkit.CookieManager
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.Toast
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

/** The page, in a WebView, from the app's own loopback server (LOTTO-0106 §4.4).
 *
 *  The server starts on the first onStart, on a fresh port and token, and
 *  runs until the app's process ends, so switching away and back keeps the
 *  page as it was. Every route needs the token, which reaches the server as
 *  the lotto_token cookie that no other app can read. On a return,
 *  android_entry.resume() decides whether to rebuild in the background.
 *  Every Python call runs off the main thread. */
class MainActivity : Activity() {
    private lateinit var web: WebView
    // The port this activity's WebView has loaded, or 0 before the first.
    private var shownPort = 0

    // Opens run in order on one thread. Each menu item has its own: Fetch older
    // results waits for its download, and must hold up neither the next open
    // nor Refresh results.
    private val lifecycle: ExecutorService = Executors.newSingleThreadExecutor()
    private val refreshes: ExecutorService = Executors.newSingleThreadExecutor()
    private val downloads: ExecutorService = Executors.newSingleThreadExecutor()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        web = WebView(this)
        web.settings.javaScriptEnabled = true  // the page's buttons post with XHR
        web.webViewClient = object : WebViewClient() {
            // The app's own page stays here; any other link opens in the browser.
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                // The port too: another app's loopback page must not load here.
                if (request.url.host == "127.0.0.1" && request.url.port == shownPort) return false
                try {
                    startActivity(Intent(Intent.ACTION_VIEW, request.url))
                } catch (_: ActivityNotFoundException) {
                    Toast.makeText(this@MainActivity, R.string.no_browser, Toast.LENGTH_LONG).show()
                }
                return true
            }

            // open()'s poll() is lost if the page was reloading at that moment,
            // so a check it started would finish unseen (INV-140).
            override fun onPageFinished(view: WebView, url: String) = askProgress()
        }
        web.loadData(getString(R.string.starting), "text/plain; charset=utf-8", null)
        // From Android 15 the window reaches under the system bars. The frame
        // pads the page clear of them; a WebView ignores its own padding.
        val frame = FrameLayout(this)
        frame.fitsSystemWindows = true
        frame.addView(web)
        setContentView(frame)
        askPermissions()
        lifecycle.execute { EveningWorker.schedule(this) }
    }

    override fun onStart() {
        super.onStart()
        open()
    }

    /** A tapped notice, with the page already open: the same as a return. The
     *  manifest's singleTop brings the tap here, not to a second activity. */
    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        open()
    }

    override fun onDestroy() {
        // The server is left running: the next activity in this process finds
        // it through resume(), and it ends with the process.
        lifecycle.shutdown()
        refreshes.shutdown()
        downloads.shutdown()
        web.destroy()
        super.onDestroy()
    }

    /** Import the inbox, then resume the running server or start one: the
     *  first build reads what was just imported (§4.2). A page already on
     *  screen is kept unless resume() says to reload it (INV-180); its own
     *  poll() reloads it if a build ended while the app was away, or once one
     *  resume() started is done. A failed import is said and the page still
     *  opens (INV-181). `fresh` starts a new server and build whatever the
     *  network: the page built before SMS was allowed holds no tickets. */
    private fun open(fresh: Boolean = false) {
        lifecycle.execute {
            val written = SmsReader.importNew(this)
            if (written < 0) runOnUiThread {
                Toast.makeText(this, R.string.import_failed, Toast.LENGTH_LONG).show()
            }
            val entry = Py.entry(this)
            // Null for either reason to start a server: a fresh one was asked
            // for, or resume() found none running.
            val resumed = if (fresh) null else entry.callAttr("resume", written, metered())
            if (resumed == null) {
                val started = entry.callAttr("start_server").asList()
                val port = started[0].toInt()
                val token = started[1].toString()
                runOnUiThread { show(port, token) }
                return@execute
            }
            val r = resumed.asList()
            val port = r[0].toInt()
            val token = r[1].toString()
            val reload = r[2].toBoolean()
            runOnUiThread {
                if (shownPort != port) show(port, token)
                else if (reload) web.reload()  // onPageFinished asks after it
                else askProgress()
            }
        }
    }

    /** Have the page ask how its check stands; the starting text has no poll(). */
    private fun askProgress() = web.evaluateJavascript("window.poll&&poll()", null)

    /** Android's word on the network: mobile data, or a hotspot, is metered. */
    private fun metered(): Boolean =
        getSystemService(ConnectivityManager::class.java).isActiveNetworkMetered

    private fun show(port: Int, token: String) {
        shownPort = port
        val url = "http://127.0.0.1:$port/"
        val cookies = CookieManager.getInstance()
        cookies.setCookie(url, "lotto_token=$token; Path=/; HttpOnly; SameSite=Strict") {
            cookies.flush()
            web.loadUrl(url)
        }
    }

    private fun askPermissions() {
        val wanted = mutableListOf(Manifest.permission.READ_SMS)
        if (Build.VERSION.SDK_INT >= 33) wanted.add(Manifest.permission.POST_NOTIFICATIONS)
        val missing = wanted.filter { checkSelfPermission(it) != PackageManager.PERMISSION_GRANTED }
        if (missing.isNotEmpty()) requestPermissions(missing.toTypedArray(), 1)
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>,
                                            grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        // SMS allowed just now: import and rebuild, so the page shows the tickets.
        // An answer about notifications alone starts nothing (INV-130).
        val sms = permissions.indexOf(Manifest.permission.READ_SMS)
        if (sms >= 0 && grantResults[sms] == PackageManager.PERMISSION_GRANTED) open(fresh = true)
    }

    override fun onCreateOptionsMenu(menu: Menu): Boolean {
        menu.add(Menu.NONE, MENU_REFRESH, Menu.NONE, R.string.menu_refresh)
        menu.add(Menu.NONE, MENU_FETCH_OLDER, Menu.NONE, R.string.menu_fetch_older)
        return true
    }

    override fun onOptionsItemSelected(item: MenuItem): Boolean {
        val (call, worker) = when (item.itemId) {
            MENU_REFRESH -> "refresh" to refreshes
            MENU_FETCH_OLDER -> {
                Toast.makeText(this, R.string.fetch_older_running, Toast.LENGTH_SHORT).show()
                "fetch_older" to downloads
            }
            else -> return super.onOptionsItemSelected(item)
        }
        worker.execute {
            val message = Py.entry(this).callAttr(call).toString()
            runOnUiThread {
                Toast.makeText(this, message, Toast.LENGTH_LONG).show()
                web.reload()
            }
        }
        return true
    }

    private companion object {
        const val MENU_REFRESH = 1
        const val MENU_FETCH_OLDER = 2
    }
}
