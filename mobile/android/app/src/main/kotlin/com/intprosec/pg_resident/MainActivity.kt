package com.intprosec.pg_resident

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.media.AudioAttributes
import android.media.RingtoneManager
import android.provider.Settings
import android.net.Uri
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
    private val channelId = "staysync_alerts_v2"
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(channelId, "Stay Sync alerts", NotificationManager.IMPORTANCE_HIGH)
            channel.description = "PG updates, complaints and resident activity"
            channel.enableVibration(true)
            channel.setSound(RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION), AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_NOTIFICATION).build())
            (getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager).createNotificationChannel(channel)
        }
    }
    private var flutterChannel: MethodChannel? = null
    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        if (intent.getBooleanExtra("staysync_local_alert", false)) flutterChannel?.invokeMethod("opened", null)
    }
    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "staysync/update").setMethodCallHandler { call, result ->
            when (call.method) {
                "build" -> {
                    @Suppress("DEPRECATION")
                    val info = packageManager.getPackageInfo(packageName, 0)
                    @Suppress("DEPRECATION")
                    val version = if (Build.VERSION.SDK_INT >= 28) info.longVersionCode else info.versionCode.toLong()
                    result.success(version)
                }
                "open" -> {
                    val uri = Uri.parse(call.argument<String>("url") ?: "")
                    if (uri.scheme != "https" || uri.host != "play.google.com" || uri.path != "/store/apps/details" || uri.getQueryParameter("id") != packageName) {
                        result.error("invalid", "Invalid store URL", null)
                    } else try {
                        startActivity(Intent(Intent.ACTION_VIEW, uri))
                        result.success(true)
                    } catch (_: Exception) { result.error("unavailable", "Cannot open store", null) }
                }
                else -> result.notImplemented()
            }
        }
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "staysync/upi").setMethodCallHandler { call, result ->
            if (call.method != "open") { result.notImplemented(); return@setMethodCallHandler }
            val uri = Uri.parse(call.argument<String>("uri") ?: "")
            if (uri.scheme != "upi" || uri.host != "pay") { result.error("invalid", "Invalid UPI payment link", null); return@setMethodCallHandler }
            try {
                startActivity(Intent.createChooser(Intent(Intent.ACTION_VIEW, uri), "Pay using UPI"))
                result.success(true)
            } catch (_: android.content.ActivityNotFoundException) {
                result.error("unavailable", "No compatible UPI application installed. Use QR instead.", null)
            }
        }
        flutterChannel = MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "staysync/notifications")
        flutterChannel!!.setMethodCallHandler { call, result ->
                val notificationManager = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
                if (call.method == "status") {
                    result.success(if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.N) notificationManager.areNotificationsEnabled() else true)
                    return@setMethodCallHandler
                }
                if (call.method == "settings") {
                    val settings = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, packageName) else Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:$packageName"))
                    startActivity(settings)
                    result.success(true)
                    return@setMethodCallHandler
                }
                if (call.method != "show") { result.notImplemented(); return@setMethodCallHandler }
                val title = call.argument<String>("title") ?: "Stay Sync Manage"
                val body = call.argument<String>("body") ?: "New PG update"
                val manager = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
                val intent = Intent(this, MainActivity::class.java)
                intent.putExtra("staysync_local_alert", true)
                intent.flags = Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP
                val pending = PendingIntent.getActivity(this, 0, intent, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
                val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                    android.app.Notification.Builder(this, channelId)
                } else {
                    @Suppress("DEPRECATION")
                    android.app.Notification.Builder(this)
                }
                builder.setSmallIcon(R.mipmap.ic_launcher)
                    .setContentTitle(title.take(100))
                    .setContentText(body.take(150))
                    .setAutoCancel(true)
                    .setContentIntent(pending)
                    .setPriority(android.app.Notification.PRIORITY_HIGH)
                if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) builder.setDefaults(android.app.Notification.DEFAULT_ALL)
                try {
                    manager.notify(System.currentTimeMillis().toInt(), builder.build())
                    result.success(true)
                } catch (_: SecurityException) { result.error("permission", "Notification permission needed", null) }
            }
    }
}
