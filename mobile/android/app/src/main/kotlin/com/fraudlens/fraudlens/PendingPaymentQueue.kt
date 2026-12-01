package com.fraudlens.fraudlens

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject

/**
 * Persists captured UPI/Bank SMS events when MainActivity / Flutter engine is closed
 * so payments are synced and fraud-scored the moment the user reopens FraudLens.
 */
object PendingPaymentQueue {
    private const val PREFS_NAME = "fraudlens_pending_events"
    private const val KEY_QUEUE = "queue"
    private const val MAX_EVENTS = 50

    @Synchronized
    fun enqueue(
        context: Context,
        eventId: String,
        packageName: String,
        title: String,
        text: String,
        timestamp: Long,
        source: String
    ) {
        val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        val raw = prefs.getString(KEY_QUEUE, "[]") ?: "[]"
        val arr = try {
            JSONArray(raw)
        } catch (_: Exception) {
            JSONArray()
        }

        // Avoid duplicate event IDs
        for (i in 0 until arr.length()) {
            val item = arr.optJSONObject(i)
            if (item != null && item.optString("event_id") == eventId) {
                return
            }
        }

        val obj = JSONObject().apply {
            put("event_id", eventId)
            put("package_name", packageName)
            put("title", title)
            put("text", text)
            put("timestamp", timestamp)
            put("source", source)
        }
        arr.put(obj)

        // Bound queue size cleanly
        val bounded = if (arr.length() > MAX_EVENTS) {
            val trimmed = JSONArray()
            val start = arr.length() - MAX_EVENTS
            for (i in start until arr.length()) {
                trimmed.put(arr.get(i))
            }
            trimmed
        } else {
            arr
        }

        prefs.edit().putString(KEY_QUEUE, bounded.toString()).apply()
    }

    @Synchronized
    fun removeById(context: Context, eventId: String) {
        if (eventId.isEmpty()) return
        val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        val raw = prefs.getString(KEY_QUEUE, null) ?: return
        val arr = try {
            JSONArray(raw)
        } catch (_: Exception) {
            return
        }

        val updated = JSONArray()
        var changed = false
        for (i in 0 until arr.length()) {
            val obj = arr.optJSONObject(i)
            if (obj != null && obj.optString("event_id") == eventId) {
                changed = true
            } else if (obj != null) {
                updated.put(obj)
            }
        }
        if (changed) {
            prefs.edit().putString(KEY_QUEUE, updated.toString()).apply()
        }
    }

    @Synchronized
    fun drainAll(context: Context): List<Map<String, Any>> {
        val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        val raw = prefs.getString(KEY_QUEUE, null) ?: return emptyList()
        prefs.edit().remove(KEY_QUEUE).apply()

        val arr = try {
            JSONArray(raw)
        } catch (_: Exception) {
            return emptyList()
        }

        val results = mutableListOf<Map<String, Any>>()
        for (i in 0 until arr.length()) {
            val obj = arr.optJSONObject(i) ?: continue
            results.add(
                mapOf(
                    "package_name" to obj.optString("package_name", ""),
                    "title" to obj.optString("title", ""),
                    "text" to obj.optString("text", ""),
                    "timestamp" to obj.optLong("timestamp", System.currentTimeMillis()),
                    "source" to obj.optString("source", "notification")
                )
            )
        }
        return results
    }
}
