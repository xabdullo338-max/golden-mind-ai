package com.goldenmind.ai

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Intent
import android.os.Binder
import android.os.Build
import android.os.IBinder
import androidx.core.app.NotificationCompat

class ScalpingForegroundService : Service() {
    private val binder = LocalBinder()
    private var engine: ScalpingPaperEngine? = null
    private var lastNotifiedTradeId = 0L
    private var lastConnectionState: Boolean? = null
    private val notificationManager by lazy { getSystemService(NotificationManager::class.java) }

    inner class LocalBinder : Binder() { fun service(): ScalpingForegroundService = this@ScalpingForegroundService }

    override fun onCreate() {
        super.onCreate()
        createChannel()
    }

    override fun onBind(intent: Intent?): IBinder = binder

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_START, null -> startMonitoring()
            ACTION_ARM -> {
                val current = engine
                if (current?.snapshot()?.connected == true) current.setTradingAuthorized(true)
                else notifyStatus("Savdo ruxsati berilmadi", "Avval Binance ONLINE bo‘lishi kerak.")
            }
            ACTION_DISARM -> engine?.setTradingAuthorized(false)
            ACTION_STOP -> { stopMonitoring(); stopSelf() }
        }
        return START_STICKY
    }

    private fun startMonitoring() {
        if (engine != null) return
        startForeground(NOTIFICATION_ID, buildNotification("MONITORING", "Binance Spot ma’lumotlari ulanmoqda • PAPER"))
        val created = ScalpingPaperEngine(
            isMomentumStrategyEnabled = { StrategySettings.isEnabled(this, StrategySettings.SCALP_MOMENTUM) },
            onSnapshot = { snap ->
            if (!snap.connected && snap.tradingAuthorized) engine?.setTradingAuthorized(false)
            if (lastConnectionState != snap.connected) {
                lastConnectionState = snap.connected
                if (snap.connected) notifyStatus("ROBOT ONLINE", "Binance bozor ma’lumotlari kelmoqda. Savdo faqat alohida ruxsat bilan.")
                else if (snap.lastMessageAgeMs != null) notifyStatus("ROBOT OFFLINE", "Internet yoki Binance ulanishi uzildi. Savdo ruxsati bekor qilindi.")
            }
            updateNotification(snap)
            val latest = snap.trades.firstOrNull()
            if (latest != null && latest.id > lastNotifiedTradeId) {
                lastNotifiedTradeId = latest.id
                notifyStatus("PAPER ${latest.side}: ${latest.symbol}", "Narx: ${latest.price} • ${latest.reason}")
            }
            latestSnapshot = snap
        })
        engine = created
        latestSnapshot = created.snapshot()
        created.start()
    }

    private fun stopMonitoring() {
        engine?.setTradingAuthorized(false)
        engine?.stop()
        engine = null
        latestSnapshot = latestSnapshot.copy(connected = false, tradingAuthorized = false, status = "Monitoring to‘xtatildi")
        notificationManager.cancel(NOTIFICATION_ID)
    }

    private fun updateNotification(snap: ScalpingPaperSnapshot) {
        val state = if (!snap.connected) "OFFLINE" else if (snap.tradingAuthorized) "ONLINE • SAVDO RUXSATI BOR" else "ONLINE • FAQAT MONITORING"
        val detail = "${snap.analysesLastMinute} tahlil/min • ${snap.openPositions} ochiq PAPER pozitsiya"
        notificationManager.notify(NOTIFICATION_ID, buildNotification(state, detail))
    }

    private fun buildNotification(title: String, body: String): Notification {
        val openApp = PendingIntent.getActivity(this, 1, Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        val stop = PendingIntent.getService(this, 2, Intent(this, ScalpingForegroundService::class.java).setAction(ACTION_STOP),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(android.R.drawable.stat_notify_sync)
            .setContentTitle("Golden Mind AI • $title")
            .setContentText(body)
            .setStyle(NotificationCompat.BigTextStyle().bigText(body))
            .setContentIntent(openApp)
            .addAction(android.R.drawable.ic_media_pause, "TO‘XTATISH", stop)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setPriority(NotificationCompat.PRIORITY_LOW)
            .build()
    }

    private fun notifyStatus(title: String, body: String) {
        notificationManager.notify((System.currentTimeMillis() % Int.MAX_VALUE).toInt(),
            NotificationCompat.Builder(this, EVENT_CHANNEL_ID)
                .setSmallIcon(android.R.drawable.stat_notify_sync)
                .setContentTitle("Golden Mind AI • $title")
                .setContentText(body)
                .setAutoCancel(true)
                .setPriority(NotificationCompat.PRIORITY_DEFAULT)
                .build())
    }

    private fun createChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            notificationManager.createNotificationChannel(NotificationChannel(CHANNEL_ID, "Golden Mind AI holati", NotificationManager.IMPORTANCE_LOW))
            notificationManager.createNotificationChannel(NotificationChannel(EVENT_CHANNEL_ID, "Golden Mind AI savdo xabarlari", NotificationManager.IMPORTANCE_DEFAULT))
        }
    }

    companion object {
        const val ACTION_START = "com.goldenmind.ai.scalp.START"
        const val ACTION_ARM = "com.goldenmind.ai.scalp.ARM"
        const val ACTION_DISARM = "com.goldenmind.ai.scalp.DISARM"
        const val ACTION_STOP = "com.goldenmind.ai.scalp.STOP"
        const val CHANNEL_ID = "gmai_scalp_service"
        const val EVENT_CHANNEL_ID = "gmai_scalp_events"
        const val NOTIFICATION_ID = 7301
        @Volatile var latestSnapshot = ScalpingPaperSnapshot(false, null, 0, 0, 300.0, 0.0, 0, emptyList(), emptyList(), "Boshlanmagan")
            private set
    }
}
