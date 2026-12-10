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

data class SpotOrderResult(val orderId: Long, val symbol: String, val side: String, val status: String, val executedQuantity: Double, val quoteQuantity: Double)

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
    private val baseUrl: String = "https://testnet.binance.vision"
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


    private fun signedPost(path: String, params: List<Pair<String, String>>): JSONObject {
        val credentials = credentialStore.read()
            ?: throw BinanceSpotException("Avval Binance API kalitlarini ulang.")
        if (serverTimeOffsetMs == 0L) syncServerTime()
        val parts = params.map { "${encode(it.first)}=${encode(it.second)}" }.toMutableList()
        parts += "recvWindow=5000"
        parts += "timestamp=${System.currentTimeMillis() + serverTimeOffsetMs}"
        val unsigned = parts.joinToString("&")
        val payload = unsigned + "&signature=" + hmacSha256(credentials.secretKey, unsigned)
        val connection = (URL(baseUrl.trimEnd('/') + path).openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            connectTimeout = 10000
            readTimeout = 15000
            doOutput = true
            setRequestProperty("Accept", "application/json")
            setRequestProperty("Content-Type", "application/x-www-form-urlencoded")
            setRequestProperty("X-MBX-APIKEY", credentials.apiKey)
        }
        try {
            connection.outputStream.use { it.write(payload.toByteArray(StandardCharsets.UTF_8)) }
            val code = connection.responseCode
            val stream = if (code in 200..299) connection.inputStream else connection.errorStream
            val body = stream?.bufferedReader()?.use { it.readText() }.orEmpty()
            if (code !in 200..299) {
                val detail = runCatching { JSONObject(body).optString("msg") }.getOrDefault("")
                throw BinanceSpotException("Buyurtma rad etildi (HTTP $code). $detail", code)
            }
            return JSONObject(body)
        } finally {
            connection.disconnect()
        }
    }

    /**
     * Sends a Binance Spot TESTNET MARKET order only after an explicit UI confirmation.
     * BUY amount is quote USDT; SELL amount is base-asset quantity.
     * This method is not called by the bot automatically in this build. Mainnet is intentionally not enabled yet.
     */
    fun submitMarketOrder(
        symbol: String,
        side: String,
        amount: Double,
        liveConfirmed: Boolean
    ): SpotOrderResult {
        if (!liveConfirmed) throw BinanceSpotException("Haqiqiy order uchun alohida tasdiq talab qilinadi.")
        require(amount.isFinite() && amount > 0.0) { "Miqdor musbat bo‘lishi kerak." }
        val normalizedSymbol = symbol.uppercase()
        val normalizedSide = side.uppercase()
        if (normalizedSide != "BUY" && normalizedSide != "SELL") {
            throw BinanceSpotException("Faqat BUY yoki SELL Spot order ruxsat etiladi.")
        }
        val rules = symbolRules(normalizedSymbol)
        if (rules.status != "TRADING") throw BinanceSpotException("$normalizedSymbol hozir savdoga ochiq emas.")
        if (rules.quoteAsset != "USDT") throw BinanceSpotException("Hozircha faqat USDT bilan juftliklar qo‘llab-quvvatlanadi.")
        val price = publicPrice(normalizedSymbol)
        val params = mutableListOf(
            "symbol" to normalizedSymbol,
            "side" to normalizedSide,
            "type" to "MARKET",
            "newOrderRespType" to "FULL"
        )
        if (normalizedSide == "BUY") {
            val quoteAmount = java.math.BigDecimal.valueOf(amount).setScale(2, java.math.RoundingMode.DOWN)
            val minNotional = rules.minNotional?.toDoubleOrNull() ?: 5.0
            if (quoteAmount.toDouble() < minNotional) {
                throw BinanceSpotException("Minimal order qiymati $minNotional USDT.")
            }
            val account = accountSnapshot()
            val usdtFree = account.balances.firstOrNull { it.asset == "USDT" }?.free ?: 0.0
            if (quoteAmount.toDouble() > usdtFree) throw BinanceSpotException("USDT erkin balansi yetarli emas.")
            params += "quoteOrderQty" to quoteAmount.toPlainString()
        } else {
            val step = rules.stepSize?.toBigDecimalOrNull()
                ?: throw BinanceSpotException("Binance LOT_SIZE qoidasi olinmadi.")
            val raw = java.math.BigDecimal.valueOf(amount)
            val quantity = raw.divide(step, 0, java.math.RoundingMode.DOWN).multiply(step).stripTrailingZeros()
            val minQty = rules.minQty?.toBigDecimalOrNull() ?: java.math.BigDecimal.ZERO
            if (quantity < minQty || quantity.signum() <= 0) {
                throw BinanceSpotException("Sotish miqdori minimal LOT_SIZE talabiga yetmaydi.")
            }
            val minNotional = rules.minNotional?.toDoubleOrNull() ?: 5.0
            if (quantity.toDouble() * price < minNotional) {
                throw BinanceSpotException("Order qiymati minimal $minNotional USDT dan kam.")
            }
            val account = accountSnapshot()
            val freeBase = account.balances.firstOrNull { it.asset == rules.baseAsset }?.free ?: 0.0
            if (quantity.toDouble() > freeBase) throw BinanceSpotException("${rules.baseAsset} erkin balansi yetarli emas.")
            params += "quantity" to quantity.toPlainString()
        }
        val json = signedPost("/api/v3/order", params)
        return SpotOrderResult(
            orderId = json.optLong("orderId"),
            symbol = json.optString("symbol"),
            side = json.optString("side"),
            status = json.optString("status"),
            executedQuantity = json.optString("executedQty", "0").toDoubleOrNull() ?: 0.0,
            quoteQuantity = json.optString("cummulativeQuoteQty", "0").toDoubleOrNull() ?: 0.0
        )
    }
}
