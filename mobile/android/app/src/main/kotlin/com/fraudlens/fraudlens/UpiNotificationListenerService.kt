package com.fraudlens.fraudlens

import android.content.Intent
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import android.util.Log

class UpiNotificationListenerService : NotificationListenerService() {

    companion object {
        private const val TAG = "FraudLensNotification"
        const val ACTION_UPI_NOTIFICATION = "com.fraudlens.fraudlens.UPI_NOTIFICATION"
        const val EXTRA_EVENT_ID = "event_id"
        const val EXTRA_PACKAGE = "package_name"
        const val EXTRA_TITLE = "title"
        const val EXTRA_TEXT = "text"
        const val EXTRA_TIMESTAMP = "timestamp"

        val SUPPORTED_PACKAGES = setOf(
            "com.google.android.apps.nbu.paisa.user", // Google Pay
            "com.phonepe.app",                       // PhonePe
            "net.one97.paytm",                        // Paytm UPI
        )
    }

    override fun onNotificationPosted(sbn: StatusBarNotification?) {
        super.onNotificationPosted(sbn)
        if (sbn == null) return

        val pkg = sbn.packageName ?: return
        if (!SUPPORTED_PACKAGES.contains(pkg)) return

        val extras = sbn.notification.extras ?: return
        val title = extras.getCharSequence("android.title")?.toString() ?: ""
        val text = extras.getCharSequence("android.text")?.toString() ?: ""
        val bigText = extras.getCharSequence("android.bigText")?.toString() ?: ""
        val combinedText = if (bigText.isNotEmpty()) "$text $bigText" else text

        // Persist to pending queue first so events captured while app is closed aren't lost
        val eventId = "upi_${sbn.postTime}_${combinedText.hashCode()}"
        PendingPaymentQueue.enqueue(
            context = this,
            eventId = eventId,
            packageName = pkg,
            title = title,
            text = combinedText,
            timestamp = sbn.postTime,
            source = "notification"
        )

        // Broadcast to MainActivity via local intent
        val intent = Intent(ACTION_UPI_NOTIFICATION).apply {
            putExtra(EXTRA_EVENT_ID, eventId)
            putExtra(EXTRA_PACKAGE, pkg)
            putExtra(EXTRA_TITLE, title)
            putExtra(EXTRA_TEXT, combinedText)
            putExtra(EXTRA_TIMESTAMP, sbn.postTime)
            setPackage(packageName)
        }
        sendBroadcast(intent)
    }
}
