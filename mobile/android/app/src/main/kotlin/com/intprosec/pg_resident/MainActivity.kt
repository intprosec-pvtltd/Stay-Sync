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
        setIntent(intent)
        if (intent.getBooleanExtra("staysync_local_alert", false)) {
            flutterChannel?.let { channel ->
                channel.invokeMethod("opened", intent.getStringExtra("staysync_alert_id"))
                intent.removeExtra("staysync_local_alert")
                intent.removeExtra("staysync_alert_id")
            }
        }
    }
    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "staysync/files").setMethodCallHandler { call, result ->
            if (call.method == "download") {
                val name = call.argument<String>("name")?.substringAfterLast('/')?.substringAfterLast('\\')?.replace(Regex("[^a-zA-Z0-9._-]"), "_")
                val bytes = call.argument<ByteArray>("bytes")
                if (name.isNullOrBlank() || bytes == null || name == "." || name == "..") {
                    result.error("INVALID_FILE", "Invalid download", null)
                    return@setMethodCallHandler
                }
                if (Build.VERSION.SDK_INT < 29) {
                    result.error("UNSUPPORTED", "Downloads require Android 10 or later", null)
                    return@setMethodCallHandler
                }
                val mime = when (name.substringAfterLast('.').lowercase()) {
                    "pdf" -> "application/pdf"
                    "jpg", "jpeg" -> "image/jpeg"
                    "png" -> "image/png"
                    "csv" -> "text/csv"
                    else -> "application/octet-stream"
                }
                // MediaStore uses scoped storage; no broad storage permissions.
                val values = android.content.ContentValues().apply {
                    put(android.provider.MediaStore.MediaColumns.DISPLAY_NAME, name)
                    put(android.provider.MediaStore.MediaColumns.MIME_TYPE, mime)
                    put(android.provider.MediaStore.MediaColumns.RELATIVE_PATH, android.os.Environment.DIRECTORY_DOWNLOADS + "/Stay Sync")
                    put(android.provider.MediaStore.MediaColumns.IS_PENDING, 1)
                }
                var uri: Uri? = null
                try {
                    val destination = contentResolver.insert(android.provider.MediaStore.Downloads.EXTERNAL_CONTENT_URI, values)
                        ?: throw java.io.IOException("Unable to create download")
                    uri = destination
                    contentResolver.openOutputStream(destination)?.use { it.write(bytes) }
                        ?: throw java.io.IOException("Unable to write download")
                    values.clear()
                    values.put(android.provider.MediaStore.MediaColumns.IS_PENDING, 0)
                    if (contentResolver.update(destination, values, null, null) != 1) throw java.io.IOException("Unable to finalize download")
                    val savedName = contentResolver.query(destination, arrayOf(android.provider.MediaStore.MediaColumns.DISPLAY_NAME), null, null, null)?.use { cursor ->
                        if (cursor.moveToFirst()) cursor.getString(0) else name
                    } ?: name
                    result.success("Stay Sync/$savedName")
                } catch (e: Exception) {
                    uri?.let { try { contentResolver.delete(it, null, null) } catch (_: Exception) {} }
                    result.error("DOWNLOAD_FAILED", "Unable to save file in Downloads", null)
                }
                return@setMethodCallHandler
            }
            if (call.method != "openPdf") { result.notImplemented(); return@setMethodCallHandler }
            try {
                val bytes = call.arguments as ByteArray
                val dir = java.io.File(cacheDir, "private_previews").apply { mkdirs() }
                dir.listFiles()?.filter { System.currentTimeMillis() - it.lastModified() > 3600000 }?.forEach { it.delete() }
                val file = java.io.File.createTempFile("identity_", ".pdf", dir)
                file.writeBytes(bytes)
                val uri = androidx.core.content.FileProvider.getUriForFile(this, "$packageName.privatefiles", file)
                startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(uri,"application/pdf").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION))
                result.success(null)
            } catch (e: Exception) { result.error("PDF_UNAVAILABLE", "No PDF viewer available or document could not be opened", null) }
        }
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "staysync/privacy").setMethodCallHandler { call, result ->
            if (call.method != "secure") { result.notImplemented(); return@setMethodCallHandler }
            if (call.arguments == true) window.addFlags(android.view.WindowManager.LayoutParams.FLAG_SECURE)
            else window.clearFlags(android.view.WindowManager.LayoutParams.FLAG_SECURE)
            result.success(null)
        }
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
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "staysync/explore").setMethodCallHandler { call, result ->
            if (call.method != "open") { result.notImplemented(); return@setMethodCallHandler }
            try {
                startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://staysyncexplore.com/")))
                result.success(null)
            } catch (_: Exception) {
                result.error("unavailable", "Cannot open Stay Sync Explore", null)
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
                if (call.method == "takeOpened") {
                    val id = if (intent.getBooleanExtra("staysync_local_alert", false)) intent.getStringExtra("staysync_alert_id") ?: "" else null
                    intent.removeExtra("staysync_local_alert")
                    intent.removeExtra("staysync_alert_id")
                    result.success(id)
                    return@setMethodCallHandler
                }
                if (call.method != "show") { result.notImplemented(); return@setMethodCallHandler }
                val title = call.argument<String>("title") ?: "Stay Sync Manage"
                val body = call.argument<String>("body") ?: "New PG update"
                val manager = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
                val intent = Intent(this, MainActivity::class.java)
                intent.putExtra("staysync_local_alert", true)
                val alertId = call.argument<String>("alert_id") ?: ""
                intent.putExtra("staysync_alert_id", alertId)
                intent.flags = Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP
                val pending = PendingIntent.getActivity(this, alertId.toIntOrNull() ?: System.currentTimeMillis().toInt(), intent, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
                val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                    android.app.Notification.Builder(this, channelId)
                } else {
                    @Suppress("DEPRECATION")
                    android.app.Notification.Builder(this)
                }
                builder.setSmallIcon(R.drawable.ic_staysync_notification)
                    .setLargeIcon(android.graphics.BitmapFactory.decodeResource(resources, R.mipmap.ic_launcher))
                    .setColor(0xFF762DA3.toInt())
                    .setStyle(android.app.Notification.BigTextStyle().bigText(body))
                    .setShowWhen(true)
                    .setWhen(System.currentTimeMillis())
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
