package com.leo.mobilehub

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.media.AudioManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.SystemClock
import android.telecom.TelecomManager
import android.view.KeyEvent
import android.webkit.JavascriptInterface
import android.webkit.PermissionRequest
import android.webkit.WebChromeClient
import android.webkit.WebView
import android.webkit.WebViewClient
import android.app.Activity
import android.app.AlertDialog
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.view.Gravity
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.TextView
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat

class MainActivity : Activity() {
    private lateinit var webView: WebView
    private var urlDialogOpen = false
    private val defaultUrl = "https://info-indicators-shake-cube.trycloudflare.com"

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableLockScreenWake()
        requestRuntimePermissions()

        webView = WebView(this)
        setContentView(webView)

        val prefs = getSharedPreferences("leo_prefs", Context.MODE_PRIVATE)
        val defaultUrl = "https://info-indicators-shake-cube.trycloudflare.com"
        val serverUrl = prefs.getString("server_url", defaultUrl) ?: defaultUrl

        webView.settings.javaScriptEnabled = true
        webView.settings.domStorageEnabled = true
        webView.settings.mediaPlaybackRequiresUserGesture = false
        webView.addJavascriptInterface(LeoAndroidBridge(this), "LeoAndroid")

        webView.webViewClient = object : WebViewClient() {
            override fun onReceivedError(
                view: WebView?,
                request: android.webkit.WebResourceRequest?,
                error: android.webkit.WebResourceError?
            ) {
                super.onReceivedError(view, request, error)
                if (request?.isForMainFrame == true) {
                    runOnUiThread {
                        showServerUrlDialog("Could not connect. Enter your PC's Cloudflare or LAN URL:")
                    }
                }
            }
        }
        webView.webChromeClient = object : WebChromeClient() {
            override fun onPermissionRequest(request: PermissionRequest) {
                request.grant(request.resources)
            }
        }
        webView.loadUrl(serverUrl)
        startWakeServiceIfPermitted()
    }

    private fun showServerUrlDialog(message: String = "Enter LEO Server URL (Cloudflare or LAN):") {
        val prefs = getSharedPreferences("leo_prefs", Context.MODE_PRIVATE)
        val input = android.widget.EditText(this).apply {
            setText(prefs.getString("server_url", "https://info-indicators-shake-cube.trycloudflare.com"))
            hint = "https://....trycloudflare.com"
            setSingleLine(true)
        }
        android.app.AlertDialog.Builder(this)
            .setTitle("LEO Server URL")
            .setMessage(message)
            .setView(input)
            .setPositiveButton("Connect") { _, _ ->
                val url = input.text.toString().trim()
                if (url.isNotEmpty()) {
                    prefs.edit().putString("server_url", url).apply()
                    webView.loadUrl(url)
                }
            }
            .setNegativeButton("Cancel", null)
            .show()
    }

    override fun onNewIntent(intent: Intent?) {
        super.onNewIntent(intent)
        if (intent?.getBooleanExtra("wake_leo", false) == true) {
            webView.post {
                webView.evaluateJavascript("if (typeof toggleHelmetMode === 'function' && !helmetOn) toggleHelmetMode();", null)
            }
        }
    }

    private fun enableLockScreenWake() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O_MR1) {
            setShowWhenLocked(true)
            setTurnScreenOn(true)
        }
    }

    private fun startWakeServiceIfPermitted() {
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
            val svc = Intent(this, LeoWakeService::class.java)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                startForegroundService(svc)
            } else {
                startService(svc)
            }
        }
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        startWakeServiceIfPermitted()
    }

    private fun requestRuntimePermissions() {
        val perms = mutableListOf(
            Manifest.permission.RECORD_AUDIO,
            Manifest.permission.CALL_PHONE,
            Manifest.permission.READ_CONTACTS,
            Manifest.permission.READ_PHONE_STATE
        )
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            perms.add(Manifest.permission.ANSWER_PHONE_CALLS)
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            perms.add(Manifest.permission.POST_NOTIFICATIONS)
        }
        val missing = perms.filter {
            ContextCompat.checkSelfPermission(this, it) != PackageManager.PERMISSION_GRANTED
        }
        if (missing.isNotEmpty()) {
            ActivityCompat.requestPermissions(this, missing.toTypedArray(), 101)
        }
    }

    inner class LeoAndroidBridge(private val ctx: Context) {
        @JavascriptInterface
        fun startWakeService() {
            startWakeServiceIfPermitted()
        }

        @JavascriptInterface
        fun stopWakeService() {
            ctx.stopService(Intent(ctx, LeoWakeService::class.java))
        }

        @JavascriptInterface
        fun saveServerUrl(url: String) {
            ctx.getSharedPreferences("leo_prefs", Context.MODE_PRIVATE)
                .edit().putString("server_url", url.trim()).apply()
        }

        @JavascriptInterface
        fun callNumber(number: String): Boolean {
            if (ContextCompat.checkSelfPermission(ctx, Manifest.permission.CALL_PHONE) != PackageManager.PERMISSION_GRANTED) {
                return false
            }
            val intent = Intent(Intent.ACTION_CALL, Uri.parse("tel:$number"))
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            ctx.startActivity(intent)
            return true
        }

        @JavascriptInterface
        @Suppress("DEPRECATION")
        fun endCall(): Boolean {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                val tm = ctx.getSystemService(Context.TELECOM_SERVICE) as? TelecomManager ?: return false
                if (ContextCompat.checkSelfPermission(ctx, Manifest.permission.ANSWER_PHONE_CALLS) == PackageManager.PERMISSION_GRANTED) {
                    return tm.endCall()
                }
            }
            return false
        }

        @JavascriptInterface
        @Suppress("DEPRECATION")
        fun answerCall(): Boolean {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                val tm = ctx.getSystemService(Context.TELECOM_SERVICE) as? TelecomManager ?: return false
                if (ContextCompat.checkSelfPermission(ctx, Manifest.permission.ANSWER_PHONE_CALLS) == PackageManager.PERMISSION_GRANTED) {
                    tm.acceptRingingCall()
                    return true
                }
            }
            return false
        }

        @JavascriptInterface
        fun mediaControl(action: String): Boolean {
            val am = ctx.getSystemService(Context.AUDIO_SERVICE) as? AudioManager ?: return false
            val code = when (action) {
                "next" -> KeyEvent.KEYCODE_MEDIA_NEXT
                "prev" -> KeyEvent.KEYCODE_MEDIA_PREVIOUS
                else -> KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE
            }
            val now = SystemClock.uptimeMillis()
            am.dispatchMediaKeyEvent(KeyEvent(now, now, KeyEvent.ACTION_DOWN, code, 0))
            am.dispatchMediaKeyEvent(KeyEvent(now, now, KeyEvent.ACTION_UP, code, 0))
            return true
        }

        @JavascriptInterface
        fun getContacts(): String {
            if (androidx.core.content.ContextCompat.checkSelfPermission(
                    ctx,
                    Manifest.permission.READ_CONTACTS
                ) != android.content.pm.PackageManager.PERMISSION_GRANTED
            ) {
                return "[]"
            }
            val arr = org.json.JSONArray()
            val seen = HashSet<String>()
            val uri = android.provider.ContactsContract.CommonDataKinds.Phone.CONTENT_URI
            val proj = arrayOf(
                android.provider.ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME,
                android.provider.ContactsContract.CommonDataKinds.Phone.NUMBER
            )
            ctx.contentResolver.query(uri, proj, null, null, null)?.use { cursor ->
                val nameIdx = cursor.getColumnIndex(android.provider.ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME)
                val numIdx = cursor.getColumnIndex(android.provider.ContactsContract.CommonDataKinds.Phone.NUMBER)
                while (cursor.moveToNext()) {
                    val name = if (nameIdx >= 0) cursor.getString(nameIdx)?.trim() ?: "" else ""
                    val num = if (numIdx >= 0) cursor.getString(numIdx)?.trim() ?: "" else ""
                    if (name.isNotEmpty() && num.isNotEmpty()) {
                        val key = "${name.lowercase()}|$num"
                        if (seen.add(key)) {
                            val obj = org.json.JSONObject()
                            obj.put("name", name)
                            obj.put("tel", num)
                            arr.put(obj)
                        }
                    }
                }
            }
            return arr.toString()
        }
    }
}
