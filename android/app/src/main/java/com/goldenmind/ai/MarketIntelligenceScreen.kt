package com.goldenmind.ai

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import java.net.HttpURLConnection
import java.net.URL
import java.util.Locale

private val IntelBg = Color(0xFF050812)
private val IntelCard = Color(0xFF0D1628)
private val IntelMuted = Color(0xFFA9B4C7)
private val IntelGreen = Color(0xFF31D49B)
private val IntelRed = Color(0xFFFF6B78)
private val IntelAmber = Color(0xFFFFC62E)

private fun getCandles(symbol: String, interval: String): List<CandlePoint> {
    val hosts = listOf("https://data-api.binance.vision", "https://api.binance.com", "https://api1.binance.com")
    var last: Exception? = null
    for (host in hosts) {
        try {
            val url = URL("$host/api/v3/klines?symbol=$symbol&interval=$interval&limit=100")
            val connection = url.openConnection() as HttpURLConnection
            connection.connectTimeout = 7000
            connection.readTimeout = 9000
            val code = connection.responseCode
            val body = (if (code in 200..299) connection.inputStream else connection.errorStream)
                ?.bufferedReader()?.use { it.readText() }.orEmpty()
            connection.disconnect()
            if (code !in 200..299) throw IllegalStateException("Binance HTTP $code")
            val array = JSONArray(body)
            val list = buildList {
                for (i in 0 until (array.length() - 1).coerceAtLeast(0)) {
                    val c = array.getJSONArray(i)
                    add(CandlePoint(c.getLong(0), c.getString(1).toDouble(), c.getString(2).toDouble(),
                        c.getString(3).toDouble(), c.getString(4).toDouble(), c.getString(5).toDouble()))
                }
            }
            return list
        } catch (e: Exception) { last = e }
    }
    throw IllegalStateException("Binance bozor ma’lumoti olinmadi: ${last?.message ?: "tarmoq xatosi"}")
}

@Composable
fun MarketIntelligenceScreen() {
    val context = LocalContext.current
    var symbol by remember { mutableStateOf("BTCUSDT") }
    var interval by remember { mutableStateOf("15m") }
    var snapshot by remember { mutableStateOf<IndicatorSnapshot?>(null) }
    var backtest by remember { mutableStateOf<BacktestSummary?>(null) }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var reload by remember { mutableIntStateOf(0) }

    LaunchedEffect(symbol, interval, reload) {
        if (!StrategySettings.isEnabled(context, StrategySettings.AI_INTELLIGENCE)) {
            busy = false
            error = "AI Market Intelligence strategiyasi o‘chirilgan. Uni Strategiyalar bo‘limidan yoqing."
            return@LaunchedEffect
        }
        busy = true
        error = null
        val result = withContext(Dispatchers.IO) {
            runCatching {
                val data = getCandles(symbol, interval)
                MarketIntelligence.analyze(symbol, data) to data
            }
        }
        result.onSuccess { pair ->
            snapshot = pair.first
            backtest = runCatching { MarketIntelligence.backtest(pair.second) }.getOrNull()
        }.onFailure { error = it.message }
        busy = false
    }

    LazyColumn(
        Modifier.fillMaxSize().padding(16.dp),
        contentPadding = PaddingValues(bottom = 28.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        item {
            Column {
                Text("AI MARKET INTELLIGENCE", color = IntelAmber, fontSize = 22.sp, fontWeight = FontWeight.ExtraBold)
                Text("Ko‘p indikatorli texnik tahlil • faqat Binance Spot ma’lumotlari", color = IntelMuted, fontSize = 11.sp)
            }
        }
        item {
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                listOf("BTCUSDT", "ETHUSDT", "SOLUSDT").forEach {
                    FilterChip(selected = symbol == it, onClick = { symbol = it }, label = { Text(it, fontSize = 10.sp) })
                }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf("1m", "5m", "15m", "1h", "4h").forEach {
                    FilterChip(selected = interval == it, onClick = { interval = it }, label = { Text(it) })
                }
            }
        }
        item {
            Button(onClick = { reload++ }, enabled = !busy, modifier = Modifier.fillMaxWidth()) {
                Text(if (busy) "TAHLIL QILINMOQDA..." else "BOZORNI YANGILASH")
            }
        }
        error?.let { msg -> item {
            Surface(color = Color(0xFF321A22), shape = RoundedCornerShape(14.dp)) {
                Text(msg, color = IntelRed, modifier = Modifier.padding(14.dp), fontSize = 12.sp)
            }
        } }
        snapshot?.let { s ->
            item {
                Surface(color = IntelCard, shape = RoundedCornerShape(18.dp)) {
                    Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text(s.symbol + " • " + interval, color = Color.White, fontSize = 18.sp, fontWeight = FontWeight.Bold)
                        Text("$" + "%.6f".format(Locale.US, s.lastPrice), color = IntelAmber, fontSize = 26.sp, fontWeight = FontWeight.ExtraBold)
                        Text(s.trend, color = if (s.trend.contains("UP")) IntelGreen else IntelRed, fontWeight = FontWeight.Bold)
                        Text(s.signal, color = when(s.signal) { "BUY CANDIDATE" -> IntelGreen; "SELL / AVOID" -> IntelRed; else -> IntelAmber }, fontSize = 18.sp, fontWeight = FontWeight.ExtraBold)
                        Text("Signal confidence score: ${s.confidence}/100 • Bu ehtimollik yoki foyda kafolati emas.", color = IntelMuted, fontSize = 10.sp)
                    }
                }
            }
            item {
                Surface(color = IntelCard, shape = RoundedCornerShape(18.dp)) {
                    Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        Text("INDICATOR PANEL", color = IntelAmber, fontWeight = FontWeight.Bold)
                        IntelRow("EMA 9", s.ema9)
                        IntelRow("EMA 21", s.ema21)
                        IntelRow("EMA 50", s.ema50)
                        IntelRow("RSI 14", s.rsi14)
                        IntelRow("MACD", s.macd)
                        IntelRow("MACD signal", s.macdSignal)
                        IntelRow("MACD histogram", s.macdHistogram)
                        IntelRow("Bollinger upper", s.bollingerUpper)
                        IntelRow("Bollinger middle", s.bollingerMiddle)
                        IntelRow("Bollinger lower", s.bollingerLower)
                        IntelRow("ATR 14 %", s.atr14Pct)
                        IntelRow("Volume ratio", s.volumeRatio)
                    }
                }
            }
            backtest?.let { b ->
                item {
                    Surface(color = IntelCard, shape = RoundedCornerShape(18.dp)) {
                        Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(9.dp)) {
                            Text("TARIXIY BACKTEST • 100 SHAM", color = IntelAmber, fontWeight = FontWeight.Bold)
                            Text("Boshlang‘ich virtual kapital: 1,000 USDT • EMA 9/21 + RSI filtri", color = IntelMuted, fontSize = 10.sp)
                            IntelRow("Yopilgan savdolar", b.trades.toDouble())
                            IntelRow("Yutuqli savdolar", b.wins.toDouble())
                            IntelRow("Zararli savdolar", b.losses.toDouble())
                            IntelRow("Win rate %", b.winRatePct)
                            IntelRow("Net PnL %", b.netPnlPct)
                            IntelRow("Max drawdown %", b.maxDrawdownPct)
                            IntelRow("Profit factor", b.profitFactor)
                            Text("Backtest kelajak natijasini kafolatlamaydi; tarixiy ma’lumot va soddalashtirilgan fee/slippage modeliga asoslangan.", color = IntelMuted, fontSize = 10.sp)
                        }
                    }
                }
            }
            item {
                Surface(color = IntelCard, shape = RoundedCornerShape(18.dp)) {
                    Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text("SIGNAL SABABLARI", color = IntelAmber, fontWeight = FontWeight.Bold)
                        s.reasons.forEach { Text("• $it", color = IntelMuted, fontSize = 12.sp) }
                    }
                }
            }
        }
        item {
            Text("Bu modul hozircha tahlil va signal nomzodlarini beradi. U avtomatik savdo yubormaydi; order dvigateli alohida risk va tasdiq tekshiruvlaridan o‘tadi.", color = IntelMuted, fontSize = 10.sp)
        }
    }
}

@Composable
private fun IntelRow(label: String, value: Double) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
        Text(label, color = IntelMuted, fontSize = 12.sp)
        Text("%.6f".format(Locale.US, value), color = Color.White, fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
    }
}
