package com.goldenmind.ai

import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.nio.charset.StandardCharsets
import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec

data class SpotBalance(val asset: String, val free: Double, val locked: Double) {
    val total: Double get() = free + locked
}

data class SpotAccountSnapshot(
    val canTrade: Boolean,
    val canWithdraw: Boolean,
    val canDeposit: Boolean,
    val balances: List<SpotBalance>
)

data class SpotSymbolRules(
    val symbol: String,
    val status: String,
    val baseAsset: String,
    val quoteAsset: String,
    val minQty: String?,
    val stepSize: String?,
    val minNotional: String?
)

class BinanceSpotException(message: String, val httpCode: Int? = null) : Exception(message)

/**
 * Direct-to-Binance Spot REST client.
 * API secrets remain on-device and are never sent as request parameters.
 * This first integration intentionally exposes account read + market metadata only;
 * order placement is added only after preview, risk gates and explicit confirmation exist.
 */
class BinanceSpotClient(
    private val credentialStore: BinanceCredentialStore,
    private val baseUrl: String = "https://api.binance.com"
) {
    @Volatile private var serverTimeOffsetMs: Long = 0L

    private fun encode(value: String): String =
        URLEncoder.encode(value, StandardCharsets.UTF_8.name())

    private fun hmacSha256(secret: String, payload: String): String {
        val mac = Mac.getInstance("HmacSHA256")
        mac.init(SecretKeySpec(secret.toByteArray(StandardCharsets.UTF_8), "HmacSHA256"))
        return mac.doFinal(payload.toByteArray(StandardCharsets.UTF_8))
            .joinToString("") { "%02x".format(it) }
    }

    private fun request(
        path: String,
        params: List<Pair<String, String>> = emptyList(),
        signed: Boolean = false
    ): String {
        val credentials = if (signed) credentialStore.read()
            ?: throw BinanceSpotException("Avval Binance API kalitlarini ulang.") else null

        val queryParts = params.map { "${encode(it.first)}=${encode(it.second)}" }.toMutableList()
        if (signed) {
            queryParts += "recvWindow=5000"
            queryParts += "timestamp=${System.currentTimeMillis() + serverTimeOffsetMs}"
            val unsignedQuery = queryParts.joinToString("&")
            queryParts += "signature=${hmacSha256(credentials!!.secretKey, unsignedQuery)}"
        }
        val query = queryParts.joinToString("&")
        val url = URL(baseUrl.trimEnd('/') + path + if (query.isNotEmpty()) "?$query" else "")
        val connection = (url.openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            connectTimeout = 10000
            readTimeout = 12000
            setRequestProperty("Accept", "application/json")
            credentials?.let { setRequestProperty("X-MBX-APIKEY", it.apiKey) }
        }
        try {
            val code = connection.responseCode
            val stream = if (code in 200..299) connection.inputStream else connection.errorStream
            val body = stream?.bufferedReader()?.use { it.readText() }.orEmpty()
            if (code !in 200..299) {
                val detail = runCatching { JSONObject(body).optString("msg") }.getOrDefault("")
                throw BinanceSpotException(
                    when (code) {
                        401, 403 -> "Binance API ruxsat bermadi. Kalitlar va API ruxsatlarini tekshiring. $detail"
                        418, 429 -> "Binance so‘rovlar chegarasi: biroz kutib qayta urinib ko‘ring."
                        451 -> "Binance bu tarmoq yoki hududdan API so‘rovini chekladi (HTTP 451)."
                        else -> "Binance API xatosi (HTTP $code). $detail"
                    },
                    code
                )
            }
            return body
        } finally {
            connection.disconnect()
        }
    }

    fun syncServerTime() {
        val before = System.currentTimeMillis()
        val json = JSONObject(request("/api/v3/time"))
        val after = System.currentTimeMillis()
        val serverTime = json.getLong("serverTime")
        serverTimeOffsetMs = serverTime - ((before + after) / 2L)
    }

    fun publicPrice(symbol: String): Double {
        val json = JSONObject(request("/api/v3/ticker/price", listOf("symbol" to symbol.uppercase())))
        return json.getString("price").toDouble()
    }

    fun accountSnapshot(): SpotAccountSnapshot {
        if (serverTimeOffsetMs == 0L) syncServerTime()
        val json = JSONObject(request("/api/v3/account", signed = true))
        val source = json.optJSONArray("balances") ?: JSONArray()
        val balances = buildList {
            for (index in 0 until source.length()) {
                val item = source.getJSONObject(index)
                val free = item.optString("free", "0").toDoubleOrNull() ?: 0.0
                val locked = item.optString("locked", "0").toDoubleOrNull() ?: 0.0
                if (free > 0.0 || locked > 0.0) {
                    add(SpotBalance(item.optString("asset"), free, locked))
                }
            }
        }.sortedByDescending { it.total }
        return SpotAccountSnapshot(
            canTrade = json.optBoolean("canTrade"),
            canWithdraw = json.optBoolean("canWithdraw"),
            canDeposit = json.optBoolean("canDeposit"),
            balances = balances
        )
    }

    fun symbolRules(symbol: String): SpotSymbolRules {
        val root = JSONObject(request("/api/v3/exchangeInfo", listOf("symbol" to symbol.uppercase())))
        val item = root.optJSONArray("symbols")?.optJSONObject(0)
            ?: throw BinanceSpotException("Savdo juftligi topilmadi: $symbol")
        val filters = item.optJSONArray("filters") ?: JSONArray()
        var minQty: String? = null
        var stepSize: String? = null
        var minNotional: String? = null
        for (index in 0 until filters.length()) {
            val filter = filters.getJSONObject(index)
            when (filter.optString("filterType")) {
                "LOT_SIZE" -> {
                    minQty = filter.optString("minQty")
                    stepSize = filter.optString("stepSize")
                }
                "MIN_NOTIONAL", "NOTIONAL" -> minNotional = filter.optString("minNotional")
            }
        }
        return SpotSymbolRules(
            symbol = item.optString("symbol"),
            status = item.optString("status"),
            baseAsset = item.optString("baseAsset"),
            quoteAsset = item.optString("quoteAsset"),
            minQty = minQty,
            stepSize = stepSize,
            minNotional = minNotional
        )
    }
}
