package com.goldenmind.ai

import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import org.json.JSONObject
import java.util.ArrayDeque
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.Executors
import java.util.concurrent.ScheduledExecutorService
import java.util.concurrent.TimeUnit
import kotlin.math.max

/**
 * Public Binance Spot bookTicker scanner + simulated PAPER execution only.
 *
 * This class has no authenticated Binance client and cannot place exchange orders.
 * It evaluates market state once per second; it does not promise or force a trade count.
 */
data class ScalpingTick(
    val symbol: String,
    val bid: Double,
    val ask: Double,
    val bidQuantity: Double,
    val askQuantity: Double,
    val eventTime: Long,
    val receivedAt: Long
) {
    val mid: Double get() = (bid + ask) / 2.0
    val spreadPct: Double get() = if (mid > 0.0) (ask - bid) / mid * 100.0 else Double.POSITIVE_INFINITY
}

data class ScalpingPaperTrade(
    val id: Long,
    val symbol: String,
    val side: String,
    val price: Double,
    val quantity: Double,
    val fee: Double,
    val estimatedSlippage: Double,
    val realizedPnl: Double?,
    val timestamp: Long,
    val reason: String
)

data class ScalpingPaperSnapshot(
    val connected: Boolean,
    val lastMessageAgeMs: Long?,
    val analysesLastMinute: Int,
    val paperActionsLastMinute: Int,
    val balanceUsdt: Double,
    val realizedPnlUsdt: Double,
    val openPositions: Int,
    val latestTicks: List<ScalpingTick>,
    val trades: List<ScalpingPaperTrade>,
    val status: String,
    val riskStatus: String = "Risk guard: faol",
    val signalStatus: String = "Signal diagnostikasi: ma’lumot kutilmoqda",
    val tradingAuthorized: Boolean = false,
    val opportunityScore: Int = 0,
    val activeStrategy: String = "SCANNING"
)

class ScalpingPaperEngine(
    private val symbols: List<String> = listOf("BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "ADAUSDT", "DOGEUSDT", "TRXUSDT", "LINKUSDT", "AVAXUSDT", "DOTUSDT", "LTCUSDT", "BCHUSDT", "ATOMUSDT", "NEARUSDT", "UNIUSDT", "XLMUSDT", "HBARUSDT", "SUIUSDT"),
    private val initialBalanceUsdt: Double = 300.0,
    private val maxPositionUsdt: Double = 10.0,
    private val maxActionsPerMinute: Int = 300,
    private val maxSpreadPct: Double = 0.08,
    private val feeRate: Double = 0.001,
    private val slippageRate: Double = 0.0005,
    private val onSnapshot: (ScalpingPaperSnapshot) -> Unit
) {
    private data class Position(
        val quantity: Double,
        val entryGrossCost: Double,
        val entryPrice: Double,
        val openedAt: Long
    )

    private val lock = Any()
    private val client = OkHttpClient.Builder()
        .pingInterval(20, TimeUnit.SECONDS)
        .build()
    private val ticks = ConcurrentHashMap<String, ScalpingTick>()
    private val histories = ConcurrentHashMap<String, ArrayDeque<Double>>()
    private val positions = mutableMapOf<String, Position>()
    private val riskPolicy = ScalpRiskPolicy()
    private var riskStatus = "Risk guard: faol"
    private var signalStatus = "Signal diagnostikasi: ma’lumot kutilmoqda"
    private var latestOpportunityScore = 0
    private var latestStrategy = "SCANNING"
    private val trades = ArrayDeque<ScalpingPaperTrade>()
    private val actionTimes = ArrayDeque<Long>()
    private val analysisTimes = ArrayDeque<Long>()
    private var balance = initialBalanceUsdt
    private var realizedPnl = 0.0
    private var lastActionAt = mutableMapOf<String, Long>()
    private var connected = false
    @Volatile private var tradingAuthorized = false
    private var lastMessageAt: Long? = null
    private var status = "Boshlanmagan"
    private var nextTradeId = 1L
    private var socket: WebSocket? = null
    private var scheduler: ScheduledExecutorService? = null
    private var restScheduler: ScheduledExecutorService? = null
    private var reconnectFuture: java.util.concurrent.ScheduledFuture<*>? = null
    private var reconnectAttempt = 0
    // Binance documents this market-data-only host separately from the primary stream host.
    // Rotate both hosts and supported TLS ports so a DNS failure on one hostname is not terminal.
    private val webSocketHosts = listOf("data-stream.binance.vision", "stream.binance.com")
    private var nextWebSocketHostIndex = 0
    private var nextWebSocketPort = 443
    private var lastEndpoint = "data-stream.binance.vision:443"
    private var lastConnectionError: String? = null
    @Volatile private var running = false

    init {
        require(symbols.isNotEmpty()) { "Kamida bitta Spot juftligi kerak." }
        require(symbols.all { it.matches(Regex("[A-Z0-9]{5,20}")) }) { "Noto‘g‘ri symbol." }
        require(initialBalanceUsdt > 0.0 && maxPositionUsdt > 0.0)
        require(maxActionsPerMinute in 1..300)
        require(maxSpreadPct > 0.0 && feeRate >= 0.0 && slippageRate >= 0.0)
    }

    fun setTradingAuthorized(authorized: Boolean) { synchronized(lock) { tradingAuthorized = authorized && connected; signalStatus = if (tradingAuthorized) "Qo‘lda savdo ruxsati berildi" else "Savdo ruxsati yo‘q — faqat monitoring" }; publish() }

    fun start() {
        synchronized(lock) {
            if (running) return
            running = true
            status = "Binance public WebSocket ulanmoqda • PAPER ONLY"
        }
        scheduler = Executors.newSingleThreadScheduledExecutor()
        restScheduler = Executors.newSingleThreadScheduledExecutor()
        connectWebSocket()
        scheduler?.scheduleAtFixedRate({ evaluateOnce() }, 0, 1, TimeUnit.SECONDS)
        // REST fallback keeps public market monitoring available when a WebSocket
        // hostname/port is blocked by carrier DNS or network policy.
        restScheduler?.scheduleWithFixedDelay({ pollRestMarketData() }, 0, 3, TimeUnit.SECONDS)
    }

    private fun connectWebSocket() {
        if (!running) return
        val streams = symbols.joinToString("/") { "${it.lowercase()}@bookTicker" }
        val endpoint = synchronized(lock) {
            val host = webSocketHosts[nextWebSocketHostIndex]
            nextWebSocketHostIndex = (nextWebSocketHostIndex + 1) % webSocketHosts.size
            val port = nextWebSocketPort
            nextWebSocketPort = if (port == 443) 9443 else 443
            lastEndpoint = "$host:$port"
            host to port
        }
        val (host, port) = endpoint
        val request = Request.Builder()
            .url("wss://$host:$port/stream?streams=$streams")
            .build()
        val newSocket = client.newWebSocket(request, object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) {
                synchronized(lock) {
                    if (!running) {
                        webSocket.close(1000, "Engine stopped")
                        return
                    }
                    socket = webSocket
                    reconnectAttempt = 0
                    lastConnectionError = null
                    reconnectFuture?.cancel(false)
                    reconnectFuture = null
                    connected = true
                    status = "Ulandi • $host:$port • faqat PAPER"
                }
                publish()
            }

            override fun onMessage(webSocket: WebSocket, text: String) {
                if (!running) return
                runCatching { parseTick(text) }.onSuccess { tick ->
                    ticks[tick.symbol] = tick
                    synchronized(lock) {
                        lastMessageAt = tick.receivedAt
                        val history = histories.getOrPut(tick.symbol) { ArrayDeque() }
                        history.addLast(tick.mid)
                        while (history.size > 8) history.removeFirst()
                    }
                }
            }

            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                synchronized(lock) {
                    if (socket === webSocket) {
                        socket = null
                        connected = false
                        tradingAuthorized = false
                        lastConnectionError = "WebSocket yopildi: kod $code, sabab: " + (reason.ifBlank { "ko‘rsatilmagan" })
                        status = lastConnectionError ?: "WebSocket yopildi"
                    }
                }
                scheduleReconnect()
                publish()
            }

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                synchronized(lock) {
                    if (socket === webSocket) {
                        socket = null
                        connected = false
                        tradingAuthorized = false
                        lastConnectionError = "WebSocket xatosi ($host:$port): " + t.javaClass.simpleName + ": " + (t.message ?: "sabab ko‘rsatilmagan") + " • HTTP " + (response?.code?.toString() ?: "javob yo‘q")
                        status = lastConnectionError ?: "WebSocket xatosi"
                    }
                }
                scheduleReconnect()
                publish()
            }
        })
        synchronized(lock) {
            if (running && socket == null) socket = newSocket else newSocket.cancel()
        }
    }

    private fun scheduleReconnect() {
        synchronized(lock) {
            if (!running || scheduler == null || socket != null || reconnectFuture?.isDone == false) return
            reconnectAttempt = (reconnectAttempt + 1).coerceAtMost(8)
            val delaySeconds = (1L shl (reconnectAttempt - 1)).coerceAtMost(60L)
            status = (lastConnectionError?.let { it + " • " } ?: "") + "Keyingi manzil: $lastEndpoint • qayta ulanish: ${delaySeconds}s"
            reconnectFuture = scheduler?.schedule({
                if (running) connectWebSocket()
            }, delaySeconds, TimeUnit.SECONDS)
        }
    }

    fun stop() {
        running = false
        synchronized(lock) {
            reconnectFuture?.cancel(true)
            reconnectFuture = null
        }
        socket?.close(1000, "PAPER engine stopped")
        socket = null
        scheduler?.shutdownNow()
        scheduler = null
        restScheduler?.shutdownNow()
        restScheduler = null
        synchronized(lock) {
            connected = false
            tradingAuthorized = false
            status = "To‘xtatildi • virtual balans saqlandi faqat shu sessiyada"
        }
        publish()
    }

    fun snapshot(): ScalpingPaperSnapshot {
        synchronized(lock) {
            val now = System.currentTimeMillis()
            trimTimes(analysisTimes, now)
            trimTimes(actionTimes, now)
            return ScalpingPaperSnapshot(
                connected = connected,
                lastMessageAgeMs = lastMessageAt?.let { max(0L, now - it) },
                analysesLastMinute = analysisTimes.size,
                paperActionsLastMinute = actionTimes.size,
                balanceUsdt = balance,
                realizedPnlUsdt = realizedPnl,
                openPositions = positions.size,
                latestTicks = symbols.mapNotNull { ticks[it] },
                trades = trades.toList().takeLast(100).reversed(),
                status = status,
                riskStatus = riskStatus,
                signalStatus = signalStatus,
                tradingAuthorized = tradingAuthorized,
                opportunityScore = latestOpportunityScore,
                activeStrategy = latestStrategy
            )
        }
    }

    private fun parseTick(raw: String): ScalpingTick {
        val root = JSONObject(raw)
        val data = root.optJSONObject("data") ?: root
        val symbol = data.getString("s").uppercase()
        require(symbol in symbols) { "Ruxsat etilmagan symbol." }
        val bid = data.getString("b").toDouble()
        val ask = data.getString("a").toDouble()
        val bidQty = data.getString("B").toDouble()
        val askQty = data.getString("A").toDouble()
        require(bid > 0.0 && ask >= bid && bidQty >= 0.0 && askQty >= 0.0) {
            "Noto‘g‘ri order-book qiymatlari."
        }
        return ScalpingTick(
            symbol, bid, ask, bidQty, askQty,
            data.optLong("E", System.currentTimeMillis()),
            System.currentTimeMillis()
        )
    }

    private fun pollRestMarketData() {
        if (!running) return
        val encodedSymbols = symbols.joinToString(prefix = "[", postfix = "]", separator = ",") {
            "\"$it\""
        }
        val path = "/api/v3/ticker/bookTicker?symbols=" +
            java.net.URLEncoder.encode(encodedSymbols, "UTF-8")
        val hosts = listOf("https://data-api.binance.vision", "https://api.binance.com", "https://api1.binance.com")
        var lastError: String? = null
        for (host in hosts) {
            if (!running) return
            val request = Request.Builder().url(host + path).get().build()
            try {
                client.newCall(request).execute().use { response ->
                    if (!response.isSuccessful) error("HTTP ${response.code}")
                    val body = response.body?.string() ?: error("Bo‘sh REST javobi")
                    val array = org.json.JSONArray(body)
                    val received = System.currentTimeMillis()
                    synchronized(lock) {
                        for (i in 0 until array.length()) {
                            val item = array.getJSONObject(i)
                            val symbol = item.getString("symbol").uppercase()
                            if (symbol !in symbols) continue
                            val bid = item.getString("bidPrice").toDouble()
                            val ask = item.getString("askPrice").toDouble()
                            val bidQty = item.getString("bidQty").toDouble()
                            val askQty = item.getString("askQty").toDouble()
                            if (bid <= 0.0 || ask < bid) continue
                            val tick = ScalpingTick(symbol, bid, ask, bidQty, askQty, received, received)
                            ticks[symbol] = tick
                            val history = histories.getOrPut(symbol) { ArrayDeque() }
                            history.addLast(tick.mid)
                            while (history.size > 8) history.removeFirst()
                        }
                        if (ticks.isNotEmpty()) {
                            connected = true
                            lastMessageAt = received
                            status = "ONLINE • REST fallback • $host • PAPER ONLY"
                            if (lastConnectionError != null) {
                                signalStatus = "WebSocket uzildi; REST bozor oqimi zaxira sifatida ishlayapti"
                            }
                        }
                    }
                }
                publish()
                return
            } catch (e: Exception) {
                lastError = e.javaClass.simpleName + ": " + (e.message ?: "network error")
            }
        }
        synchronized(lock) {
            if (!connected || lastMessageAt == null || System.currentTimeMillis() - (lastMessageAt ?: 0L) > 5_000L) {
                connected = false
                tradingAuthorized = false
                lastConnectionError = "REST fallback ham ulanmayapti: ${lastError ?: "tarmoq xatosi"}"
                status = lastConnectionError ?: "OFFLINE"
            }
        }
        publish()
    }

    private fun evaluateOnce() {
        if (!running) return
        val now = System.currentTimeMillis()
        synchronized(lock) {
            trimTimes(analysisTimes, now)
            trimTimes(actionTimes, now)
            if (connected && lastMessageAt != null && now - lastMessageAt!! > 5_000L) {
                connected = false
                tradingAuthorized = false
                status = "OFFLINE • bozor ma’lumoti 5 soniyadan beri kelmadi"
                socket?.cancel()
                socket = null
                scheduleReconnect()
            }
            riskPolicy.refreshDay(now, currentEquity())
            val blockers = mutableListOf<String>()
            val candidates = symbols.mapNotNull { symbol ->
                val tick = ticks[symbol] ?: return@mapNotNull null
                if (now - tick.receivedAt > 2_000L) return@mapNotNull null
                val history = histories[symbol]?.toList() ?: return@mapNotNull null
                if (history.size < 6) return@mapNotNull null
                OpportunityRadar.evaluate(tick, history, maxSpreadPct).let { signal ->
                    Triple(tick, symbol, signal)
                }
            }.sortedByDescending { it.third.score }
            val best = candidates.firstOrNull()
            latestOpportunityScore = best?.third?.score ?: 0
            latestStrategy = best?.third?.strategy ?: "DATA_WARMUP"

            symbols.forEach { symbol ->
                val tick = ticks[symbol]
                if (tick == null) {
                    blockers += "$symbol: ticker kutilmoqda"
                    return@forEach
                }
                if (now - tick.receivedAt > 2_000L) {
                    blockers += "$symbol: ticker eskirgan"
                    return@forEach
                }
                analysisTimes.addLast(now)
                val history = histories[symbol]?.toList()
                if (history == null || history.size < 6) {
                    blockers += "$symbol: radar uchun ma’lumot yig‘ilyapti"
                    return@forEach
                }
                val signal = OpportunityRadar.evaluate(tick, history, maxSpreadPct)
                val position = positions[symbol]
                if (position == null) {
                    if (!tradingAuthorized) {
                        blockers += "$symbol: monitoring — qo‘lda PAPER ruxsati kerak"
                        return@forEach
                    }
                    val cooldownPassed = now - (lastActionAt[symbol] ?: 0L) >= 10_000L
                    when {
                        tick.spreadPct > maxSpreadPct -> blockers += "$symbol: spread yuqori"
                        !signal.eligible -> blockers += "$symbol: Opportunity Radar ${signal.score}/100 — signal yetarli emas"
                        !cooldownPassed -> blockers += "$symbol: 10 soniyalik qayta kirish kutishi"
                        else -> {
                            signalStatus = "$symbol: ${signal.strategy} • score ${signal.score}/100 • momentum ${String.format(java.util.Locale.US, "%.4f", signal.momentumPct)}%"
                            paperBuy(tick, now, signal.momentumPct, signal.bidShare)
                            if (positions.containsKey(symbol)) blockers += "$symbol: PAPER BUY • ${signal.score}/100"
                        }
                    }
                } else {
                    val stopHit = tick.mid <= position.entryPrice * 0.997
                    val takeHit = tick.mid >= position.entryPrice * 1.004
                    val momentumReversed = signal.momentumPct <= -0.01
                    if (stopHit || takeHit || momentumReversed) {
                        val reason = when {
                            stopHit -> "Virtual stop threshold"
                            takeHit -> "Virtual take-profit threshold"
                            else -> "Momentum reversed"
                        }
                        paperSell(tick, now, reason)
                        blockers += "$symbol: PAPER SELL • $reason"
                    } else {
                        blockers += "$symbol: pozitsiya ochiq, chiqish signali kutilmoqda"
                    }
                }
            }
            signalStatus = blockers.take(3).joinToString(" • ").ifBlank { "Opportunity Radar: imkoniyatlar saralanmoqda" }
            if (riskPolicy.cooldownRemainingMs(now) > 0L) {
                riskStatus = "4 ta ketma-ket zarar: ${riskPolicy.cooldownRemainingMs(now) / 1000L}s cooldown"
            } else if (riskPolicy.isDailyLossLocked()) {
                riskStatus = "Kunlik zarar chegarasi: yangi pozitsiyalar bloklangan"
            } else {
                riskStatus = "Risk Guard faol • ${riskPolicy.consecutiveLossCount()}/4 ketma-ket zarar • max 15 pozitsiya"
            }
        }
        publish()
    }

    private fun paperBuy(tick: ScalpingTick, now: Long, momentumPct: Double, imbalance: Double) {
        if (actionTimes.size >= maxActionsPerMinute) return
        val equity = currentEquity()
        val exposure = currentOpenExposure()
        val block = riskPolicy.entryBlockReason(equity, exposure, positions.size, positions.containsKey(tick.symbol))
        if (block != null) {
            riskStatus = block
            return
        }
        val spend = riskPolicy.allowedNotional(
            equity = equity,
            openExposure = exposure,
            availableBalance = balance,
            maxPositionNotional = maxPositionUsdt,
            stopDistancePct = 0.003,
            feeRate = feeRate,
            slippageRate = slippageRate
        )
        if (spend < 5.0) {
            riskStatus = "Risk sizing: ajratilgan summa minimal 5 USDT dan kam"
            return
        }
        riskStatus = "Risk guard: faol • risk/trade 0.25% • kunlik limit 1.5%"
        val executionPrice = tick.ask * (1.0 + slippageRate)
        val fee = spend * feeRate
        val quantity = (spend - fee) / executionPrice
        if (!quantity.isFinite() || quantity <= 0.0) return
        balance -= spend
        positions[tick.symbol] = Position(quantity, spend, executionPrice, now)
        lastActionAt[tick.symbol] = now
        actionTimes.addLast(now)
        appendTrade(
            ScalpingPaperTrade(
                nextTradeId++, tick.symbol, "BUY", executionPrice, quantity, fee,
                spend * slippageRate, null, now,
                "Momentum %.4f%%; bid share %.3f; spread %.4f%%".format(
                    java.util.Locale.US, momentumPct, imbalance, tick.spreadPct
                )
            )
        )
    }

    private fun paperSell(tick: ScalpingTick, now: Long, reason: String) {
        if (actionTimes.size >= maxActionsPerMinute) return
        val position = positions.remove(tick.symbol) ?: return
        val executionPrice = tick.bid * (1.0 - slippageRate)
        val grossProceeds = position.quantity * executionPrice
        val fee = grossProceeds * feeRate
        val netProceeds = grossProceeds - fee
        val pnl = netProceeds - position.entryGrossCost
        balance += netProceeds
        realizedPnl += pnl
        riskPolicy.onClosedTrade(pnl, now)
        riskPolicy.refreshDay(now, currentEquity())
        riskStatus = when {
            riskPolicy.isDailyLossLocked() -> "Kunlik zarar limiti 1.5%: yangi pozitsiyalar bloklandi"
            riskPolicy.consecutiveLossCount() >= 4 -> "Ketma-ket 4 ta zarar: pauza"
            else -> "Risk guard: faol • ketma-ket zarar ${riskPolicy.consecutiveLossCount()}/4"
        }
        lastActionAt[tick.symbol] = now
        actionTimes.addLast(now)
        appendTrade(
            ScalpingPaperTrade(
                nextTradeId++, tick.symbol, "SELL", executionPrice, position.quantity, fee,
                grossProceeds * slippageRate, pnl, now, reason
            )
        )
    }

    private fun currentOpenExposure(): Double = positions.entries.sumOf { (symbol, position) ->
        val markPrice = ticks[symbol]?.bid ?: position.entryPrice
        position.quantity * markPrice
    }

    private fun currentEquity(): Double {
        val liquidationValue = positions.entries.sumOf { (symbol, position) ->
            val markPrice = ticks[symbol]?.bid ?: position.entryPrice
            val netPrice = markPrice * (1.0 - slippageRate) * (1.0 - feeRate)
            position.quantity * netPrice
        }
        return balance + liquidationValue
    }

    private fun appendTrade(trade: ScalpingPaperTrade) {
        trades.addLast(trade)
        while (trades.size > 500) trades.removeFirst()
    }

    private fun trimTimes(queue: ArrayDeque<Long>, now: Long) {
        while (queue.isNotEmpty() && now - queue.first() >= 60_000L) queue.removeFirst()
    }

    private fun publish() {
        val value = snapshot()
        onSnapshot(value)
    }
}
