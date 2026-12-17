package com.goldenmind.ai

import android.content.Context
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowBack
import androidx.compose.material.icons.filled.Bolt
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.Locale

private val LocalBg = Color(0xFF050812)
private val LocalCard = Color(0xFF0D1628)
private val LocalMuted = Color(0xFFA9B4C7)
private val LocalGreen = Color(0xFF31D49B)
private val LocalRed = Color(0xFFFF6B78)
private val LocalAmber = Color(0xFFFFC62E)
private val LocalBlue = Color(0xFF6E8CFF)

private data class LocalMarket(
    val symbol: String, val price: Double,
    val fast: Double, val previousFast: Double,
    val slow: Double, val previousSlow: Double,
    val candleTime: Long
)

private data class LocalWallet(
    val cash: Double = 300.0,
    val quantity: Double = 0.0,
    val cost: Double = 0.0,
    val realized: Double = 0.0,
    val trades: Int = 0,
    val lastCandle: Long = 0L,
    val startEquity: Double = 300.0,
    val positionSymbol: String = "BTCUSDT",
    val lastAction: String = "Signal kutilmoqda"
)

private fun loadWallet(context: Context): LocalWallet {
    val p = context.getSharedPreferences("gmai_local_paper", Context.MODE_PRIVATE)
    return LocalWallet(
        cash = p.getFloat("cash", 300f).toDouble(),
        quantity = p.getFloat("quantity", 0f).toDouble(),
        cost = p.getFloat("cost", 0f).toDouble(),
        realized = p.getFloat("realized", 0f).toDouble(),
        trades = p.getInt("trades", 0),
        lastCandle = p.getLong("last_candle", 0L),
        startEquity = p.getFloat("start_equity", 300f).toDouble(),
        positionSymbol = p.getString("position_symbol", "BTCUSDT") ?: "BTCUSDT",
        lastAction = p.getString("last_action", "Signal kutilmoqda") ?: "Signal kutilmoqda"
    )
}

private fun saveWallet(context: Context, w: LocalWallet) {
    context.getSharedPreferences("gmai_local_paper", Context.MODE_PRIVATE).edit()
        .putFloat("cash", w.cash.toFloat())
        .putFloat("quantity", w.quantity.toFloat())
        .putFloat("cost", w.cost.toFloat())
        .putFloat("realized", w.realized.toFloat())
        .putInt("trades", w.trades)
        .putLong("last_candle", w.lastCandle)
        .putFloat("start_equity", w.startEquity.toFloat())
        .putString("position_symbol", w.positionSymbol)
        .putString("last_action", w.lastAction)
        .apply()
}

private fun httpGet(url: String): String {
    val path = URL(url).file
    val hosts = listOf("https://data-api.binance.vision", "https://api.binance.com", "https://api1.binance.com")
    var lastError: Exception? = null
    for (host in hosts) {
        val c = URL(host + path).openConnection() as HttpURLConnection
        c.connectTimeout = 7000
        c.readTimeout = 7000
        c.setRequestProperty("Accept", "application/json")
        try {
            val code = c.responseCode
            val stream = if (code in 200..299) c.inputStream else c.errorStream
            val body = stream?.bufferedReader()?.use { it.readText() } ?: ""
            if (code !in 200..299) throw IllegalStateException("Binance HTTP $code")
            return body
        } catch (e: Exception) {
            lastError = e
        } finally {
            c.disconnect()
        }
    }
    throw IllegalStateException("Binance market-data endpointlariga ulanib bo‘lmadi: ${lastError?.message ?: "tarmoq/DNS xatosi"}")
}

private fun fetchLocalMarket(symbol: String): LocalMarket {
    val ticker = JSONObject(httpGet("https://api.binance.com/api/v3/ticker/price?symbol=$symbol"))
    val price = ticker.getString("price").toDouble()
    val candles = JSONArray(httpGet("https://api.binance.com/api/v3/klines?symbol=$symbol&interval=1m&limit=60"))
    val closes = mutableListOf<Double>()
    val times = mutableListOf<Long>()
    // Ignore the forming candle; use completed 1-minute candles only.
    for (i in 0 until (candles.length() - 1).coerceAtLeast(0)) {
        val candle = candles.getJSONArray(i)
        times += candle.getLong(0)
        closes += candle.getString(4).toDouble()
    }
    if (closes.size < 25) error("EMA hisoblash uchun shamlar yetarli emas")
    fun ema(values: List<Double>, period: Int): List<Double> {
        val alpha = 2.0 / (period + 1.0)
        var current = values.first()
        return values.mapIndexed { index, value ->
            current = if (index == 0) value else alpha * value + (1.0 - alpha) * current
            current
        }
    }
    val fast = ema(closes, 9)
    val slow = ema(closes, 21)
    val last = closes.lastIndex
    return LocalMarket(symbol, price, fast[last], fast[last - 1], slow[last], slow[last - 1], times.last())
}

private fun evaluatePaperSignal(w: LocalWallet, m: LocalMarket): Pair<LocalWallet, String?> {
    if (m.candleTime <= w.lastCandle) return w to null
    val equity = w.cash + w.quantity * m.price
    if (equity <= w.startEquity * 0.97) {
        return w.copy(lastCandle = m.candleTime, lastAction = "Hisob bo‘yicha 3% zarar limiti: savdo to‘xtatildi") to "RISK_LIMIT"
    }
    val crossUp = m.previousFast <= m.previousSlow && m.fast > m.slow
    val crossDown = m.previousFast >= m.previousSlow && m.fast < m.slow
    if (w.quantity <= 0.0 && crossUp) {
        val notional = minOf(10.0, w.cash)
        if (notional < 5.0) return w.copy(lastCandle = m.candleTime) to null
        val fee = notional * 0.001
        val qty = (notional - fee) / (m.price * 1.0005)
        return w.copy(
            cash = w.cash - notional, quantity = qty, cost = notional,
            trades = w.trades + 1, lastCandle = m.candleTime,
            positionSymbol = m.symbol,
            lastAction = "PAPER BUY • ${m.symbol}"
        ) to "BUY"
    }
    if (w.quantity > 0.0 && crossDown) {
        val proceeds = w.quantity * m.price * 0.9995 * 0.999
        val pnl = proceeds - w.cost
        return w.copy(
            cash = w.cash + proceeds, quantity = 0.0, cost = 0.0,
            realized = w.realized + pnl, trades = w.trades + 1,
            lastCandle = m.candleTime, positionSymbol = "BTCUSDT",
            lastAction = "PAPER SELL • ${m.symbol} • PnL ${"%.4f".format(Locale.US, pnl)} USDT"
        ) to "SELL"
    }
    return w.copy(lastCandle = m.candleTime) to null
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun LocalPaperScreen(onBack: () -> Unit) {
    val context = androidx.compose.ui.platform.LocalContext.current
    val initialWallet = remember { loadWallet(context) }
    var symbol by remember { mutableStateOf(initialWallet.positionSymbol) }
    var market by remember { mutableStateOf<LocalMarket?>(null) }
    var wallet by remember { mutableStateOf(initialWallet) }
    var running by remember { mutableStateOf(false) }
    var loading by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var status by remember { mutableStateOf("Bot to‘xtatilgan") }

    LaunchedEffect(symbol, running) {
        while (isActive) {
            loading = true
            val result = withContext(Dispatchers.IO) { runCatching { fetchLocalMarket(symbol) } }
            result.onSuccess { fresh ->
                market = fresh
                error = null
                if (running && !StrategySettings.isEnabled(context, StrategySettings.PAPER_EMA)) {
                    status = "EMA 9/21 strategiyasi o‘chirilgan — PAPER savdo pauzada"
                } else if (running) {
                    val (updated, action) = evaluatePaperSignal(wallet, fresh)
                    if (updated != wallet) {
                        wallet = updated
                        saveWallet(context, updated)
                    }
                    if (action == "RISK_LIMIT") {
                        running = false
                        status = updated.lastAction
                    } else if (action != null) {
                        status = updated.lastAction
                    }
                }
            }.onFailure { error = it.message ?: "Bozor ma'lumoti olinmadi" }
            loading = false
            delay(15000)
        }
    }

    val price = market?.price ?: 0.0
    val equity = wallet.cash + wallet.quantity * price
    val unrealized = if (wallet.quantity > 0.0) wallet.quantity * price - wallet.cost else 0.0
    val totalPnl = wallet.realized + unrealized

    MaterialTheme(colorScheme = darkColorScheme(
        background = LocalBg, surface = LocalCard, primary = LocalBlue,
        onBackground = Color.White, onSurface = Color.White
    )) {
        Scaffold(
            containerColor = LocalBg,
            topBar = {
                TopAppBar(
                    title = { Text("Telefon rejimi", color = LocalAmber, fontWeight = FontWeight.Bold) },
                    navigationIcon = {
                        IconButton(onClick = onBack) {
                            Icon(Icons.Default.ArrowBack, "Orqaga", tint = Color.White)
                        }
                    },
                    colors = TopAppBarDefaults.topAppBarColors(containerColor = LocalBg)
                )
            }
        ) { padding ->
            LazyColumn(
                Modifier.fillMaxSize().padding(padding),
                contentPadding = PaddingValues(18.dp),
                verticalArrangement = Arrangement.spacedBy(14.dp)
            ) {
                item {
                    Surface(shape = RoundedCornerShape(20.dp), color = LocalCard) {
                        Column(Modifier.fillMaxWidth().padding(18.dp)) {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Icon(Icons.Default.Bolt, null, tint = LocalAmber, modifier = Modifier.size(28.dp))
                                Spacer(Modifier.width(10.dp))
                                Column(Modifier.weight(1f)) {
                                    Text("GOLDEN MIND AI", color = LocalAmber, fontWeight = FontWeight.ExtraBold, fontSize = 20.sp)
                                    Text("PHONE-LOCAL • PAPER ONLY", color = LocalGreen, fontSize = 10.sp, fontWeight = FontWeight.Bold)
                                }
                                Text(if (running) "RUNNING" else "STOPPED", color = if (running) LocalGreen else LocalMuted, fontSize = 10.sp)
                            }
                            Spacer(Modifier.height(10.dp))
                            Text("Server kerak emas. Hisob-kitoblar telefon xotirasida saqlanadi.", color = LocalMuted, fontSize = 12.sp)
                            Text("Haqiqiy order yuborilmaydi • LIVE savdo o‘chirilgan", color = LocalAmber, fontSize = 11.sp)
                        }
                    }
                }
                item {
                    Surface(shape = RoundedCornerShape(20.dp), color = LocalCard) {
                        Column(Modifier.fillMaxWidth().padding(18.dp)) {
                            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween) {
                                Text("Bozor", color = LocalMuted, fontSize = 12.sp)
                                Text(if (loading) "Yangilanmoqda…" else if (market != null) "BINANCE PUBLIC DATA" else "OFFLINE",
                                    color = if (market != null) LocalGreen else LocalRed, fontSize = 9.sp)
                            }
                            Spacer(Modifier.height(6.dp))
                            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween) {
                                Text(symbol, color = Color.White, fontWeight = FontWeight.Bold, fontSize = 16.sp)
                                Text(if (market != null) "\$" + "%.2f".format(Locale.US, price) else "—",
                                    color = Color.White, fontWeight = FontWeight.ExtraBold, fontSize = 24.sp)
                            }
                            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                listOf("BTCUSDT", "ETHUSDT", "SOLUSDT").forEach { pair ->
                                    FilterChip(selected = symbol == pair, onClick = { symbol = pair }, enabled = wallet.quantity <= 0.0 || wallet.positionSymbol == pair, label = { Text(pair, fontSize = 10.sp) })
                                }
                            }
                            error?.let { Text(it, color = LocalRed, fontSize = 11.sp) }
                        }
                    }
                }
                item {
                    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        LocalMetric("Virtual equity", "\$" + "%.2f".format(Locale.US, equity), LocalBlue, Modifier.weight(1f))
                        LocalMetric("Total PnL", (if (totalPnl >= 0) "+" else "") + "%.3f".format(Locale.US, totalPnl),
                            if (totalPnl >= 0) LocalGreen else LocalRed, Modifier.weight(1f))
                    }
                }
                item {
                    Surface(shape = RoundedCornerShape(20.dp), color = LocalCard) {
                        Column(Modifier.fillMaxWidth().padding(18.dp)) {
                            Text("Virtual portfolio", color = LocalMuted, fontSize = 12.sp)
                            LocalInfoRow("Cash", "\$" + "%.2f".format(Locale.US, wallet.cash))
                            LocalInfoRow("Position", "%.6f %s".format(Locale.US, wallet.quantity, wallet.positionSymbol))
                            LocalInfoRow("Realized PnL", "%.4f USDT".format(Locale.US, wallet.realized))
                            LocalInfoRow("Unrealized PnL", "%.4f USDT".format(Locale.US, unrealized))
                            LocalInfoRow("Paper trades", wallet.trades.toString())
                            LocalInfoRow("Strategy", "EMA 9 / EMA 21 • 1m")
                            LocalInfoRow("Fee / slippage model", "0.10% / 0.05%")
                        }
                    }
                }
                item {
                    Surface(shape = RoundedCornerShape(20.dp), color = LocalCard) {
                        Column(Modifier.fillMaxWidth().padding(18.dp)) {
                            Text("Bot boshqaruvi", color = LocalMuted, fontSize = 12.sp)
                            Spacer(Modifier.height(8.dp))
                            Button(
                                onClick = {
                                    running = !running
                                    status = if (running) "EMA 9/21 PAPER strategiyasi ishga tushdi" else "Bot xavfsiz to‘xtatildi"
                                },
                                modifier = Modifier.fillMaxWidth().height(50.dp),
                                colors = ButtonDefaults.buttonColors(containerColor = if (running) LocalRed else LocalGreen),
                                shape = RoundedCornerShape(14.dp)
                            ) {
                                Text(if (running) "BOTNI TO‘XTATISH" else "PAPER BOTNI ISHGA TUSHIRISH",
                                    color = Color.Black, fontWeight = FontWeight.ExtraBold)
                            }
                            Spacer(Modifier.height(8.dp))
                            Text(status, color = LocalAmber, fontSize = 11.sp)
                            Text("Faqat yopilgan 1 daqiqalik shamlar kesishmasida signal olinadi. Har pozitsiya ko‘pi bilan $10 virtual.", color = LocalMuted, fontSize = 11.sp)
                        }
                    }
                }
                item {
                    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        OutlinedButton(
                            onClick = {
                                wallet = LocalWallet()
                                saveWallet(context, wallet)
                                status = "Virtual hisob $300 ga tiklandi"
                            },
                            enabled = !running && wallet.quantity <= 0.0,
                            modifier = Modifier.weight(1f)
                        ) { Text("Hisobni reset") }
                        OutlinedButton(
                            onClick = { market = null; error = null },
                            modifier = Modifier.weight(1f)
                        ) {
                            Icon(Icons.Default.Refresh, null)
                            Spacer(Modifier.width(5.dp))
                            Text("Yangilash")
                        }
                    }
                }
                item {
                    Text("Hisobni faqat bot to‘xtagan va ochiq pozitsiya yopilganidan keyin reset qilish mumkin.",
                        color = LocalMuted, fontSize = 11.sp)
                    Text("Ilova yopilsa yoki Android fon jarayonini to‘xtatsa, bot ham to‘xtaydi. Bu sinov simulyatori; foyda kafolati yo‘q.",
                        color = LocalMuted, fontSize = 11.sp)
                }
            }
        }
    }
}

@Composable
private fun LocalMetric(label: String, value: String, color: Color, modifier: Modifier = Modifier) {
    Surface(modifier = modifier, shape = RoundedCornerShape(18.dp), color = LocalCard) {
        Column(Modifier.padding(15.dp)) {
            Text(label, color = LocalMuted, fontSize = 11.sp)
            Spacer(Modifier.height(7.dp))
            Text(value, color = color, fontWeight = FontWeight.Bold, fontSize = 19.sp)
        }
    }
}

@Composable
private fun LocalInfoRow(label: String, value: String) {
    Row(Modifier.fillMaxWidth().padding(top = 10.dp), horizontalArrangement = Arrangement.SpaceBetween) {
        Text(label, color = LocalMuted, fontSize = 12.sp)
        Text(value, color = Color.White, fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
    }
}
