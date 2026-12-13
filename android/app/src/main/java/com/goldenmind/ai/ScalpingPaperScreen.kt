package com.goldenmind.ai

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.Image
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowBack
import androidx.compose.material.icons.filled.Bolt
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import kotlinx.coroutines.delay
import java.util.Locale

private val ScalpBg = Color(0xFF050812)
private val ScalpCard = Color(0xFF0D1628)
private val ScalpMuted = Color(0xFFA9B4C7)
private val ScalpGreen = Color(0xFF27C997)
private val ScalpRed = Color(0xFFFF6677)
private val ScalpAccent = Color(0xFFFFC62E)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ScalpingPaperScreen(onBack: () -> Unit, onLegacyPaper: () -> Unit) {
    val context = LocalContext.current
    var snapshot by remember { mutableStateOf(ScalpingForegroundService.latestSnapshot) }
    val notificationPermission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { }

    LaunchedEffect(Unit) {
        if (Build.VERSION.SDK_INT >= 33 && ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            notificationPermission.launch(Manifest.permission.POST_NOTIFICATIONS)
        }
    }

    LaunchedEffect(Unit) {
        while (true) {
            snapshot = ScalpingForegroundService.latestSnapshot
            delay(1000)
        }
    }

    fun serviceAction(action: String) {
        val intent = Intent(context, ScalpingForegroundService::class.java).setAction(action)
        if (action == ScalpingForegroundService.ACTION_START) ContextCompat.startForegroundService(context, intent)
        else context.startService(intent)
    }

    val monitoring = snapshot.status != "Boshlanmagan" && !snapshot.status.contains("Monitoring to‘xtatildi")
    MaterialTheme(colorScheme = darkColorScheme(
        background = ScalpBg, surface = ScalpCard, primary = ScalpAccent,
        onBackground = Color.White, onSurface = Color.White
    )) {
        Scaffold(
            containerColor = ScalpBg,
            topBar = {
                TopAppBar(
                    title = { Column {
                        Text("Golden Mind AI", fontWeight = FontWeight.Bold, fontSize = 18.sp)
                        Text("BINANCE SPOT • PAPER EXECUTION", color = ScalpMuted, fontSize = 9.sp)
                    } },
                    navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.Default.ArrowBack, "Orqaga", tint = Color.White) } },
                    actions = { Surface(color = ScalpAccent.copy(alpha = .12f), shape = RoundedCornerShape(18.dp)) { Text("PAPER", color = ScalpAccent, modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp), fontSize = 10.sp, fontWeight = FontWeight.Bold) } },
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
                                Image(painter = painterResource(R.drawable.ic_robot_mascot), contentDescription = "Golden Mind AI robot", modifier = Modifier.size(48.dp))
                                Spacer(Modifier.width(8.dp))
                                Column(Modifier.weight(1f)) {
                                    Text("SCALPING ENGINE", color = Color.White, fontWeight = FontWeight.ExtraBold, fontSize = 16.sp)
                                    Text("Bozor oqimi • signal tahlili • virtual ijro", color = ScalpMuted, fontSize = 10.sp)
                                }
                                Surface(color = (if (snapshot.connected) ScalpGreen else ScalpRed).copy(alpha = .14f), shape = RoundedCornerShape(20.dp)) {
                                    Text(if (snapshot.connected) "ONLINE" else "OFFLINE",
                                        color = if (snapshot.connected) ScalpGreen else ScalpRed,
                                        modifier = Modifier.padding(horizontal = 9.dp, vertical = 5.dp), fontSize = 10.sp, fontWeight = FontWeight.Bold)
                                }
                            }
                            Spacer(Modifier.height(12.dp))
                            Text(snapshot.status, color = ScalpMuted, fontSize = 11.sp)
                            Spacer(Modifier.height(8.dp))
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                                Surface(color = ScalpAccent.copy(alpha = .12f), shape = RoundedCornerShape(12.dp)) {
                                    Text("RADAR ${snapshot.opportunityScore}/100", color = ScalpAccent, fontWeight = FontWeight.ExtraBold, fontSize = 11.sp, modifier = Modifier.padding(horizontal = 10.dp, vertical = 7.dp))
                                }
                                Text(snapshot.activeStrategy.replace("_", " "), color = ScalpMuted, fontSize = 10.sp)
                            }
                            Text(if (snapshot.tradingAuthorized) "SAVDO RUXSATI: BERILGAN" else "SAVDO RUXSATI: YO‘Q",
                                color = if (snapshot.tradingAuthorized) ScalpGreen else ScalpAccent, fontSize = 12.sp, fontWeight = FontWeight.Bold)
                            Text(snapshot.riskStatus, color = if (snapshot.riskStatus.contains("bloklandi") || snapshot.riskStatus.contains("pauza")) ScalpRed else ScalpGreen, fontSize = 11.sp)
                            Spacer(Modifier.height(6.dp))
                            Text("Nega savdo ochilmadi?", color = ScalpAccent, fontSize = 11.sp, fontWeight = FontWeight.SemiBold)
                            Text(snapshot.signalStatus, color = ScalpMuted, fontSize = 11.sp)
                            Text("Ma’lumot yoshi: " + (snapshot.lastMessageAgeMs?.let { "${it} ms" } ?: "—"), color = ScalpMuted, fontSize = 11.sp)
                            Spacer(Modifier.height(12.dp))
                            Button(
                                onClick = { serviceAction(if (monitoring) ScalpingForegroundService.ACTION_STOP else ScalpingForegroundService.ACTION_START) },
                                modifier = Modifier.fillMaxWidth().height(46.dp),
                                colors = ButtonDefaults.buttonColors(containerColor = if (monitoring) ScalpRed else ScalpGreen),
                                shape = RoundedCornerShape(12.dp)
                            ) { Text(if (monitoring) "MONITORINGNI TO‘XTATISH" else "MONITORINGNI BOSHLASH", color = Color(0xFF07110D), fontWeight = FontWeight.Bold) }
                            Spacer(Modifier.height(8.dp))
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                OutlinedButton(
                                    onClick = { serviceAction(ScalpingForegroundService.ACTION_ARM) },
                                    enabled = monitoring && snapshot.connected && !snapshot.tradingAuthorized,
                                    modifier = Modifier.weight(1f)
                                ) { Text("SAVDOGA RUXSAT") }
                                OutlinedButton(
                                    onClick = { serviceAction(ScalpingForegroundService.ACTION_DISARM) },
                                    enabled = snapshot.tradingAuthorized,
                                    modifier = Modifier.weight(1f)
                                ) { Text("RUXSATNI BEKOR") }
                            }
                            Text("Internet uzilsa savdo ruxsati avtomatik bekor qilinadi. Qayta ulanganda qo‘lda ruxsat bering.",
                                color = ScalpMuted, fontSize = 10.sp)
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
                item { Text("Bozor kuzatuvi", color = Color.White, fontWeight = FontWeight.SemiBold, fontSize = 15.sp) }
                items(snapshot.latestTicks, key = { it.symbol }) { tick ->
                    Surface(shape = RoundedCornerShape(14.dp), color = ScalpCard) {
                        Column(Modifier.fillMaxWidth().padding(14.dp)) {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text(tick.symbol, color = Color.White, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
                                Text("$" + "%.4f".format(Locale.US, tick.mid), color = Color.White, fontWeight = FontWeight.SemiBold)
                            }
                            Spacer(Modifier.height(5.dp))
                            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                                Text("Spread %.4f%%".format(Locale.US, tick.spreadPct), color = ScalpMuted, fontSize = 11.sp)
                                Text("Bid %.3f / Ask %.3f".format(Locale.US, tick.bidQuantity, tick.askQuantity), color = ScalpMuted, fontSize = 11.sp)
                            }
                        }
                    }
                }
                item {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        Text("Ochiq PAPER pozitsiyalar • maksimum 15", color = Color.White, fontWeight = FontWeight.SemiBold)
                        Text(snapshot.openPositions.toString(), color = ScalpAccent, fontWeight = FontWeight.Bold)
                    }
                }
                item { Text("Savdolar tarixi", color = Color.White, fontWeight = FontWeight.SemiBold, fontSize = 15.sp) }
                if (snapshot.trades.isEmpty()) {
                    item { Text("Hozircha PAPER savdo yo‘q. Monitoring va ruxsat holatini tekshiring.", color = ScalpMuted, fontSize = 12.sp) }
                } else {
                    items(snapshot.trades, key = { it.id }) { trade ->
                        Surface(shape = RoundedCornerShape(12.dp), color = ScalpCard) {
                            Column(Modifier.fillMaxWidth().padding(12.dp)) {
                                Row(verticalAlignment = Alignment.CenterVertically) {
                                    Text(trade.side, color = if (trade.side == "BUY") ScalpGreen else ScalpRed, fontWeight = FontWeight.Bold, modifier = Modifier.width(48.dp))
                                    Text(trade.symbol, color = Color.White, fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
                                    Text("$" + "%.4f".format(Locale.US, trade.price), color = Color.White, fontSize = 12.sp)
                                }
                                Text(trade.reason, color = ScalpMuted, fontSize = 10.sp)
                                trade.realizedPnl?.let { Text("PnL: " + "%.5f USDT".format(Locale.US, it), color = if (it >= 0) ScalpGreen else ScalpRed, fontSize = 11.sp) }
                            }
                        }
                    }
                }
                item { Text("Opportunity Radar hozir bookTicker va qisqa narx tarixiga asoslanadi. Depth, real trade-flow, candle timeframe va arbitrage modullari alohida ma’lumot oqimlari qo‘shilgach faollashadi. Bu modul faqat PAPER simulyatsiya qiladi; haqiqiy Binance orderlari yuborilmaydi.", color = ScalpMuted, fontSize = 10.sp) }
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
