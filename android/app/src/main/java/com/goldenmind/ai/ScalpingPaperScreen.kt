package com.goldenmind.ai

import android.os.Handler
import android.os.Looper
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowBack
import androidx.compose.material.icons.filled.Bolt
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

private val ScalpBg = Color(0xFF090B10)
private val ScalpCard = Color(0xFF141821)
private val ScalpMuted = Color(0xFF929BAA)
private val ScalpGreen = Color(0xFF27C997)
private val ScalpRed = Color(0xFFFF6677)
private val ScalpAccent = Color(0xFFE7B95A)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ScalpingPaperScreen(onBack: () -> Unit, onLegacyPaper: () -> Unit) {
    val mainHandler = remember { Handler(Looper.getMainLooper()) }
    var snapshot by remember { mutableStateOf(ScalpingPaperSnapshot(
        connected = false, lastMessageAgeMs = null, analysesLastMinute = 0,
        paperActionsLastMinute = 0, balanceUsdt = 300.0, realizedPnlUsdt = 0.0,
        openPositions = 0, latestTicks = emptyList(), trades = emptyList(), status = "Boshlanmagan"
    )) }
    val engine = remember {
        ScalpingPaperEngine(onSnapshot = { next ->
            mainHandler.post { snapshot = next }
        })
    }
    var running by remember { mutableStateOf(false) }

    DisposableEffect(engine) {
        onDispose {
            engine.stop()
            running = false
        }
    }

    MaterialTheme(colorScheme = darkColorScheme(
        background = ScalpBg, surface = ScalpCard, primary = ScalpAccent,
        onBackground = Color.White, onSurface = Color.White
    )) {
        Scaffold(
            containerColor = ScalpBg,
            topBar = {
                TopAppBar(
                    title = {
                        Column {
                            Text("Golden Mind AI", fontWeight = FontWeight.Bold, fontSize = 18.sp)
                            Text("SCALPING PAPER", color = ScalpMuted, fontSize = 10.sp)
                        }
                    },
                    navigationIcon = {
                        IconButton(onClick = onBack) {
                            Icon(Icons.Default.ArrowBack, "Orqaga", tint = Color.White)
                        }
                    },
                    actions = {
                        TextButton(onClick = onLegacyPaper) { Text("Eski PAPER", color = ScalpAccent, fontSize = 11.sp) }
                    },
                    colors = TopAppBarDefaults.topAppBarColors(containerColor = ScalpBg)
                )
            }
        ) { padding ->
            LazyColumn(
                Modifier.fillMaxSize().padding(padding),
                contentPadding = PaddingValues(16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                item {
                    Surface(shape = RoundedCornerShape(18.dp), color = ScalpCard) {
                        Column(Modifier.fillMaxWidth().padding(16.dp)) {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Icon(Icons.Default.Bolt, null, tint = ScalpAccent, modifier = Modifier.size(24.dp))
                                Spacer(Modifier.width(8.dp))
                                Column(Modifier.weight(1f)) {
                                    Text("Bir soniyalik bozor kuzatuvi", color = Color.White, fontWeight = FontWeight.SemiBold)
                                    Text("Binance Spot public data • faqat virtual savdo", color = ScalpMuted, fontSize = 11.sp)
                                }
                                Surface(color = (if (snapshot.connected) ScalpGreen else ScalpMuted).copy(alpha = .14f), shape = RoundedCornerShape(20.dp)) {
                                    Text(if (snapshot.connected) "ONLINE" else "OFFLINE", color = if (snapshot.connected) ScalpGreen else ScalpMuted,
                                        modifier = Modifier.padding(horizontal = 9.dp, vertical = 5.dp), fontSize = 10.sp, fontWeight = FontWeight.Bold)
                                }
                            }
                            Spacer(Modifier.height(12.dp))
                            Text(snapshot.status, color = ScalpMuted, fontSize = 11.sp)
                            Text(snapshot.riskStatus, color = if (snapshot.riskStatus.contains("bloklandi") || snapshot.riskStatus.contains("pauza")) ScalpRed else ScalpGreen, fontSize = 11.sp, fontWeight = FontWeight.SemiBold)
                            Spacer(Modifier.height(6.dp))
                            Text("Nega savdo ochilmadi?", color = ScalpAccent, fontSize = 11.sp, fontWeight = FontWeight.SemiBold)
                            Text(snapshot.signalStatus, color = ScalpMuted, fontSize = 11.sp)
                            Text("Ma’lumot yoshi: " + (snapshot.lastMessageAgeMs?.let { "${it} ms" } ?: "—"),
                                color = ScalpMuted, fontSize = 11.sp)
                            Spacer(Modifier.height(12.dp))
                            Button(
                                onClick = {
                                    if (running) {
                                        engine.stop()
                                        running = false
                                    } else {
                                        engine.start()
                                        running = true
                                    }
                                },
                                modifier = Modifier.fillMaxWidth().height(48.dp),
                                colors = ButtonDefaults.buttonColors(containerColor = if (running) ScalpRed else ScalpGreen),
                                shape = RoundedCornerShape(12.dp)
                            ) {
                                Text(if (running) "ROBOTNI TO‘XTATISH" else "PAPER ROBOTNI BOSHLASH",
                                    color = Color(0xFF07110D), fontWeight = FontWeight.Bold)
                            }
                        }
                    }
                }
                item {
                    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        ScalpMetric("Virtual balans", "$" + "%.2f".format(Locale.US, snapshot.balanceUsdt), Modifier.weight(1f))
                        ScalpMetric("Realized PnL", "%.4f".format(Locale.US, snapshot.realizedPnlUsdt) + " USDT", Modifier.weight(1f),
                            if (snapshot.realizedPnlUsdt >= 0) ScalpGreen else ScalpRed)
                    }
                }
                item {
                    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        ScalpMetric("Tahlillar / daqiqa", snapshot.analysesLastMinute.toString(), Modifier.weight(1f))
                        ScalpMetric("PAPER harakatlar", snapshot.paperActionsLastMinute.toString(), Modifier.weight(1f))
                    }
                }
                item {
                    Text("Bozor kuzatuvi", color = Color.White, fontWeight = FontWeight.SemiBold, fontSize = 15.sp)
                }
                items(snapshot.latestTicks, key = { it.symbol }) { tick ->
                    Surface(shape = RoundedCornerShape(14.dp), color = ScalpCard) {
                        Column(Modifier.fillMaxWidth().padding(14.dp)) {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text(tick.symbol, color = Color.White, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
                                Text("$" + "%.4f".format(Locale.US, tick.mid), color = Color.White, fontWeight = FontWeight.SemiBold)
                            }
                            Spacer(Modifier.height(5.dp))
                            Row(horizontalArrangement = Arrangement.SpaceBetween, modifier = Modifier.fillMaxWidth()) {
                                Text("Spread %.4f%%".format(Locale.US, tick.spreadPct), color = ScalpMuted, fontSize = 11.sp)
                                Text("Bid %.3f / Ask %.3f".format(Locale.US, tick.bidQuantity, tick.askQuantity), color = ScalpMuted, fontSize = 11.sp)
                            }
                        }
                    }
                }
                item {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        Text("Ochiq pozitsiyalar", color = Color.White, fontWeight = FontWeight.SemiBold)
                        Text(snapshot.openPositions.toString(), color = ScalpAccent, fontWeight = FontWeight.Bold)
                    }
                }
                item {
                    Text("Savdolar tarixi", color = Color.White, fontWeight = FontWeight.SemiBold, fontSize = 15.sp)
                }
                if (snapshot.trades.isEmpty()) {
                    item { Text("Hozircha PAPER savdo yo‘q. Signal shartlari bajarilishini kutyapti.", color = ScalpMuted, fontSize = 12.sp) }
                } else {
                    items(snapshot.trades, key = { it.id }) { trade ->
                        Surface(shape = RoundedCornerShape(12.dp), color = ScalpCard) {
                            Column(Modifier.fillMaxWidth().padding(12.dp)) {
                                Row(verticalAlignment = Alignment.CenterVertically) {
                                    Text(trade.side, color = if (trade.side == "BUY") ScalpGreen else ScalpRed,
                                        fontWeight = FontWeight.Bold, modifier = Modifier.width(48.dp))
                                    Text(trade.symbol, color = Color.White, fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
                                    Text("$" + "%.4f".format(Locale.US, trade.price), color = Color.White, fontSize = 12.sp)
                                }
                                Text(trade.reason, color = ScalpMuted, fontSize = 10.sp)
                                trade.realizedPnl?.let {
                                    Text("PnL: " + "%.5f USDT".format(Locale.US, it), color = if (it >= 0) ScalpGreen else ScalpRed, fontSize = 11.sp)
                                }
                            }
                        }
                    }
                }
                item {
                    Text("Eslatma: bu modul faqat PAPER simulyatsiya qiladi. Haqiqiy Binance orderlari yuborilmaydi; balans va tarix hozircha faqat joriy sessiyada saqlanadi.",
                        color = ScalpMuted, fontSize = 10.sp)
                }
            }
        }
    }
}

@Composable
private fun ScalpMetric(label: String, value: String, modifier: Modifier = Modifier, valueColor: Color = Color.White) {
    Surface(modifier = modifier, shape = RoundedCornerShape(14.dp), color = ScalpCard) {
        Column(Modifier.padding(14.dp)) {
            Text(label, color = ScalpMuted, fontSize = 10.sp)
            Spacer(Modifier.height(6.dp))
            Text(value, color = valueColor, fontSize = 18.sp, fontWeight = FontWeight.Bold)
        }
    }
}
