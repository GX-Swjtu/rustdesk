package com.carriez.flutter_hbb

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.util.Log
import androidx.core.app.NotificationManagerCompat
import ffi.FFI

/** Only an already connected outgoing desktop can request this notification. */
class RemoteSessionService : Service() {
    companion object {
        private const val TAG = "RemoteSessionService"
        private const val CHANNEL = "remote_desktop"
        private const val NOTIFICATION = 401
        private const val DISCONNECT = "disconnect"
        // The mobile session UUID is reused across connections. An old action
        // must not disconnect the next session, even if it is the same peer.
        private var generation = 0
        private var session: String? = null

        fun start(context: Context, id: String): Boolean {
            if (session == id) return true
            try {
                if (!NotificationManagerCompat.from(context).areNotificationsEnabled()) return false
                if (Build.VERSION.SDK_INT >= 26) {
                    val manager = context.getSystemService(NotificationManager::class.java)
                    manager.createNotificationChannel(NotificationChannel(
                        CHANNEL, context.getString(R.string.remote_session_channel),
                        NotificationManager.IMPORTANCE_LOW
                    ).apply { setShowBadge(false) })
                    if (manager.getNotificationChannel(CHANNEL)?.importance ==
                        NotificationManager.IMPORTANCE_NONE) return false
                }
                session = id
                val intent = Intent(context, RemoteSessionService::class.java)
                    .putExtra("generation", ++generation)
                if (Build.VERSION.SDK_INT >= 26) context.startForegroundService(intent)
                else context.startService(intent)
                return true
            } catch (e: RuntimeException) {
                session = null
                Log.w(TAG, "Unable to start remote session notification", e)
                return false
            }
        }

        fun stop(context: Context) {
            if (session == null) return
            session = null
            context.stopService(Intent(context, RemoteSessionService::class.java))
        }
    }

    override fun onBind(intent: Intent?) = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val id = session
        if (id == null) {
            stopSelf(startId)
            return START_NOT_STICKY
        }
        if (intent?.getIntExtra("generation", -1) != generation) return START_NOT_STICKY
        if (intent.action == DISCONNECT) {
            session = null
            FFI.disconnectRemoteSession(id)
            stopSelf(startId)
            return START_NOT_STICKY
        }
        try {
            val notification = buildNotification()
            if (Build.VERSION.SDK_INT >= 29) {
                startForeground(NOTIFICATION, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE)
            } else {
                startForeground(NOTIFICATION, notification)
            }
        } catch (e: RuntimeException) {
            Log.w(TAG, "Unable to keep the session in the foreground", e)
            session = null
            stopSelf(startId)
        }
        return START_NOT_STICKY
    }

    @Suppress("DEPRECATION")
    private fun buildNotification(): Notification {
        val flags = if (Build.VERSION.SDK_INT >= 23) PendingIntent.FLAG_IMMUTABLE else 0
        val open = PendingIntent.getActivity(this, 0,
            Intent(this, MainActivity::class.java).addFlags(
                Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP
            ), flags)
        val disconnect = PendingIntent.getService(this, generation,
            Intent(this, RemoteSessionService::class.java)
                .setAction(DISCONNECT).putExtra("generation", generation), flags)
        val builder = if (Build.VERSION.SDK_INT >= 26) Notification.Builder(this, CHANNEL)
                      else Notification.Builder(this).setPriority(Notification.PRIORITY_LOW)
        if (Build.VERSION.SDK_INT >= 31) {
            builder.setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE)
        }
        return builder.setSmallIcon(R.drawable.ic_remote_session)
            .setContentTitle(getString(R.string.remote_session_active))
            .setContentText(getString(R.string.remote_session_open))
            .setContentIntent(open)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .addAction(0, getString(R.string.remote_session_disconnect), disconnect)
            .build()
    }
}
