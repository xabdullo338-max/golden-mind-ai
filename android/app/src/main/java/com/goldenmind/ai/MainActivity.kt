package com.goldenmind.ai

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.withContext
import java.util.UUID

private val Bg = Color(0xFF050812)
private val Card = Color(0xFF0D1628)
private val Card2 = Color(0xFF16233A)
private val Txt = Color(0xFFF8FAFC)
private val Muted = Color(0xFFA9B4C7)
private val Green = Color(0xFF31D49B)
private val Red = Color(0xFFFF6B78)
private val Amber = Color(0xFFFFC62E)
private val Blue = Color(0xFF6E8CFF)
private val Purple = Color(0xFF8B6CFF)

private val GmColors = darkColorScheme(
    background = Bg,
    surface = Card,
    surfaceVariant = Card2,
    primary = Blue,
    secondary = Purple,
    onBackground = Txt,
    onSurface = Txt,
    onSurfaceVariant = Muted,
    outline = Color(0xFF47536A)
)

@Composable
fun LoginScreen(api: GoldenMindApi, onLoggedIn: () -> Unit, onLocalMode: () -> Unit) {
    var username by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var serverUrl by remember { mutableStateOf(api.getBaseUrl()) }
    Box(Modifier.fillMaxSize().background(Bg).padding(24.dp), contentAlignment = Alignment.Center) {
        Surface(shape = RoundedCornerShape(28.dp), color = Card, modifier = Modifier.fillMaxWidth()) {
            Column(Modifier.padding(24.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                Icon(Icons.Default.Bolt, null, tint = Blue, modifier = Modifier.size(48.dp))
                Text("GOLDEN MIND AI", color = Amber, fontSize = 27.sp, fontWeight = FontWeight.ExtraBold)
                Text("AI Trading & Risk Control System", color = Muted, fontSize = 13.sp)
                Spacer(Modifier.height(20.dp))
                OutlinedTextField(value = serverUrl, onValueChange = { serverUrl = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Backend URL") }, placeholder = { Text("http://192.168.x.x:8000") }, singleLine = true, shape = RoundedCornerShape(14.dp), colors = OutlinedTextFieldDefaults.colors(focusedBorderColor = Blue, unfocusedBorderColor = Color(0xFF526078), focusedLabelColor = Blue, unfocusedLabelColor = Muted, focusedTextColor = Txt, unfocusedTextColor = Txt, cursorColor = Blue))
                Spacer(Modifier.height(10.dp))
                OutlinedTextField(value = username, onValueChange = { username = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Username") }, singleLine = true, shape = RoundedCornerShape(14.dp), colors = OutlinedTextFieldDefaults.colors(focusedBorderColor = Blue, unfocusedBorderColor = Color(0xFF526078), focusedLabelColor = Blue, unfocusedLabelColor = Muted, focusedTextColor = Txt, unfocusedTextColor = Txt, cursorColor = Blue))
                Spacer(Modifier.height(10.dp))
                OutlinedTextField(value = password, onValueChange = { password = it }, modifier = Modifier.fillMaxWidth(), label = { Text("Password") }, singleLine = true, shape = RoundedCornerShape(14.dp), colors = OutlinedTextFieldDefaults.colors(focusedBorderColor = Purple, unfocusedBorderColor = Color(0xFF526078), focusedLabelColor = Purple, unfocusedLabelColor = Muted, focusedTextColor = Txt, unfocusedTextColor = Txt, cursorColor = Purple))
                error?.let { Text(it, color = Red, fontSize = 11.sp, modifier = Modifier.padding(top = 8.dp)) }
                Spacer(Modifier.height(16.dp))
                Button(onClick = {
                    if (serverUrl.isBlank()) { error = "Telefon uchun backend URLni kiriting. Masalan: http://192.168.1.100:8000"; return@Button }
                    if (!serverUrl.startsWith("http://") && !serverUrl.startsWith("https://")) { error = "Backend URL http:// yoki https:// bilan boshlanishi kerak."; return@Button }
                    api.setBaseUrl(serverUrl)
                    busy = true
                    Thread {
                        try {
                            api.login(username, password)
                            android.os.Handler(android.os.Looper.getMainLooper()).post { busy = false; onLoggedIn() }
                        } catch (e: Exception) {
                            android.os.Handler(android.os.Looper.getMainLooper()).post { busy = false; error = e.message ?: "Login failed" }
                        }
                    }.start()
                }, Modifier.fillMaxWidth().height(50.dp), shape = RoundedCornerShape(14.dp)) {
                    Text(if (busy) "CONNECTING…" else "KIRISH", color = Color.Black, fontWeight = FontWeight.ExtraBold)
                }
                Spacer(Modifier.height(10.dp))
                OutlinedButton(onClick = onLocalMode, modifier = Modifier.fillMaxWidth().height(48.dp), shape = RoundedCornerShape(14.dp)) {
                    Text("TELEFONDA SERVERsiz ISHLATISH", color = Green, fontWeight = FontWeight.Bold)
                }
                Spacer(Modifier.height(10.dp))
                Text("TESTNET • API secrets are server-side", color = Muted, fontSize = 10.sp)
            }
        }
    }
}


class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { GoldenMindApp() }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun GoldenMindApp() {
    val context = androidx.compose.ui.platform.LocalContext.current
    val api = remember { GoldenMindApi(context) }
    var selected by remember { mutableIntStateOf(0) }
    var session by remember { mutableStateOf(api.hasSession()) }
    var localMode by remember { mutableStateOf(false) }
    var health by remember { mutableStateOf<ApiHealth?>(null) }
    var accounts by remember { mutableStateOf<List<AccountInfo>>(emptyList()) }
    var market by remember { mutableStateOf<MarketTickInfo?>(null) }
    var risk by remember { mutableStateOf<RiskSnapshotInfo?>(null) }
    var refreshNonce by remember { mutableIntStateOf(0) }

    MaterialTheme(colorScheme = GmColors) {
        if (!localMode && !session) {
            LoginScreen(api, onLoggedIn = { session = true }, onLocalMode = { localMode = true })
            return@MaterialTheme
        }

        if (!localMode) {
            LaunchedEffect(refreshNonce) {
                while (isActive) {
                    try {
                        val snapshot = withContext(Dispatchers.IO) {
                            Triple(api.health(), api.accounts(), runCatching { api.market("BTCUSDT") }.getOrNull())
                        }
                        health = snapshot.first
                        accounts = snapshot.second
                        market = snapshot.third
                        risk = withContext(Dispatchers.IO) {
                            runCatching { api.riskSnapshot() }.getOrNull()
                        }
                    } catch (_: Exception) {
                        health = null
                        market = null
                    }
                    delay(5000)
                }
            }
        }

        Scaffold(
            containerColor = Bg,
            topBar = {
                CenterAlignedTopAppBar(
                    title = {
                        Column(horizontalAlignment = Alignment.CenterHorizontally) {
                            Text("GOLDEN MIND AI", color = Amber, fontWeight = FontWeight.ExtraBold, fontSize = 16.sp)
                            Text(
                                if (localMode) "LOCAL PAPER • SERVER YO‘Q" else "AI TRADING • RISK CONTROL",
                                color = Muted, fontSize = 9.sp, letterSpacing = 1.sp
                            )
                        }
                    },
                    navigationIcon = {
                        Icon(Icons.Default.Bolt, contentDescription = null, tint = Amber, modifier = Modifier.padding(start = 16.dp).size(25.dp))
                    },
                    actions = {
                        Surface(
                            color = (if (localMode) Amber else if (health?.status == "ok") Green else Red).copy(alpha = .13f),
                            shape = RoundedCornerShape(20.dp),
                            modifier = Modifier.padding(end = 14.dp)
                        ) {
                            Text(
                                if (localMode) "PAPER" else if (health?.status == "ok") "ONLINE" else "OFFLINE",
                                color = if (localMode) Amber else if (health?.status == "ok") Green else Red,
                                fontSize = 9.sp, fontWeight = FontWeight.Bold,
                                modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp)
                            )
                        }
                    },
                    colors = TopAppBarDefaults.centerAlignedTopAppBarColors(containerColor = Bg)
                )
            },
            bottomBar = {
                NavigationBar(
                    containerColor = Color(0xFF0B1220),
                    contentColor = Txt
                ) {
                    val tabs = listOf(
                        Triple("Bosh", Icons.Default.Home, 0),
                        Triple("Scalp", Icons.Default.Bolt, 1),
                        Triple("Savdo", Icons.Default.ShowChart, 2),
                        Triple("Hisob", Icons.Default.AccountBalanceWallet, 3),
                        Triple("Risk", Icons.Default.Security, 4)
                    )
                    tabs.forEach { (label, icon, index) ->
                        NavigationBarItem(
                            selected = selected == index,
                            onClick = { selected = index },
                            icon = { Icon(icon, contentDescription = label) },
                            label = { Text(label, fontSize = 10.sp, maxLines = 1) },
                            colors = NavigationBarItemDefaults.colors(
                                selectedIconColor = Amber,
                                selectedTextColor = Amber,
                                indicatorColor = Amber.copy(alpha = .13f),
                                unselectedIconColor = Muted,
                                unselectedTextColor = Muted
                            )
                        )
                    }
                }
            }
        ) { padding ->
            when (selected) {
                0 -> if (localMode) {
                    LocalModeHomeScreen(padding, onScalp = { selected = 1 }, onPaper = { selected = 2 })
                } else {
                    DashboardScreen(health, accounts, market, risk, false, null, padding) { refreshNonce++ }
                }
                1 -> ScalpingPaperScreen(onBack = { selected = 0 }, onLegacyPaper = { selected = 2 })
                2 -> if (localMode) LocalPaperScreen(onBack = { selected = 1 }) else TradeScreen(padding, api, accounts)
                3 -> if (localMode) {
                    LocalConnectionInfoScreen(padding)
                } else {
                    AccountsScreen(accounts, api, padding)
                }
                else -> if (localMode) {
                    LocalRiskInfoScreen(padding)
                } else {
                    RiskScreen(padding, api)
                }
            }
        }
    }
}

@Composable
private fun LocalModeHomeScreen(
    padding: PaddingValues,
    onScalp: () -> Unit,
    onPaper: () -> Unit
) {
    LazyColumn(
        Modifier.fillMaxSize().padding(padding),
        contentPadding = PaddingValues(20.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp)
    ) {
        item {
            Column {
                Text("Trading cockpit", color = Txt, fontSize = 25.sp, fontWeight = FontWeight.ExtraBold)
                Text("Serverga ulanmagan lokal sinov muhiti", color = Muted, fontSize = 12.sp)
            }
        }
        item {
            Surface(color = Card, shape = RoundedCornerShape(22.dp)) {
                Column(Modifier.fillMaxWidth().padding(18.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Default.Security, null, tint = Amber, modifier = Modifier.size(28.dp))
                        Spacer(Modifier.width(10.dp))
                        Column(Modifier.weight(1f)) {
                            Text("XAVFSIZ PAPER REJIM", color = Txt, fontWeight = FontWeight.Bold)
                            Text("Faqat virtual balans. Real order yuborilmaydi.", color = Muted, fontSize = 11.sp)
                        }
                        Text("LOCAL", color = Amber, fontWeight = FontWeight.Bold, fontSize = 10.sp)
                    }
                    Spacer(Modifier.height(16.dp))
                    Text("Server yo‘q: ilova telefon va internet mavjud bo‘lganda bozor ma’lumotlarini kuzatadi. Telefon o‘chsa yoki jarayon to‘xtasa, bot ham ishlamaydi.", color = Muted, fontSize = 12.sp)
                }
            }
        }
        item {
            Button(onClick = onScalp, modifier = Modifier.fillMaxWidth().height(58.dp), shape = RoundedCornerShape(16.dp), colors = ButtonDefaults.buttonColors(containerColor = Blue)) {
                Icon(Icons.Default.Bolt, null)
                Spacer(Modifier.width(8.dp))
                Text("SCALPING MONITORING", fontWeight = FontWeight.ExtraBold)
            }
        }
        item {
            OutlinedButton(onClick = onPaper, modifier = Modifier.fillMaxWidth().height(54.dp), shape = RoundedCornerShape(16.dp)) {
                Icon(Icons.Default.ShowChart, null)
                Spacer(Modifier.width(8.dp))
                Text("PAPER STRATEGIYA VA PORTFEL")
            }
        }
        item {
            Text("Haqiqiy savdo hozircha o‘chirilgan. Internet uzilganda ruxsat bekor qilinadi; qayta ulanganda savdoni qo‘lda qayta tasdiqlash kerak.", color = Muted, fontSize = 11.sp)
        }
    }
}

@Composable
private fun LocalConnectionInfoScreen(padding: PaddingValues) {
    LazyColumn(Modifier.fillMaxSize().padding(padding), contentPadding = PaddingValues(20.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
        item { Header("Ulanishlar", "Server va broker holati") }
        item {
            Surface(color = Card, shape = RoundedCornerShape(20.dp)) {
                Column(Modifier.padding(18.dp)) {
                    StatusLine("Backend", "SOZLANMAGAN", Red)
                    StatusLine("Binance API kaliti", "KIRITILMAGAN", Muted)
                    StatusLine("Bozor ma’lumoti", "Faqat public market-data", Amber)
                    StatusLine("Order yuborish", "O‘CHIRILGAN", Red)
                }
            }
        }
        item { Text("API secret yoki parolni chatga kiritmang. Broker kalitlari faqat xavfsiz backendga joylanishi kerak.", color = Muted, fontSize = 11.sp) }
    }
}

@Composable
private fun LocalRiskInfoScreen(padding: PaddingValues) {
    LazyColumn(Modifier.fillMaxSize().padding(padding), contentPadding = PaddingValues(20.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
        item { Header("Risk Center", "Lokal PAPER xavfsizlik chegaralari") }
        item {
            Surface(color = Card, shape = RoundedCornerShape(20.dp)) {
                Column(Modifier.padding(18.dp)) {
                    StatusLine("Execution", "PAPER ONLY", Amber)
                    StatusLine("Real savdo", "BLOCKED", Red)
                    StatusLine("Futures / Margin", "BLOCKED", Red)
                    StatusLine("Leverage / Martingale", "BLOCKED", Red)
                    StatusLine("Internet uzilishi", "Avto-disarm", Green)
                    StatusLine("Himoyalangan mablag‘", "Real pul ishlatilmaydi", Green)
                }
            }
        }
    }
}

@Composable
fun Header(title: String, subtitle: String, modifier: Modifier = Modifier) {
    Column(modifier) {
        Text(title, color = Amber, fontSize = 25.sp, fontWeight = FontWeight.ExtraBold)
        Spacer(Modifier.height(4.dp))
        Text(subtitle, color = Muted, fontSize = 12.sp)
    }
}

@Composable
fun StatCard(label: String, value: String, detail: String, positive: Boolean = true) {
    Surface(shape = RoundedCornerShape(18.dp), color = Card, modifier = Modifier.width(160.dp)) {
        Column(Modifier.padding(16.dp)) {
            Text(label, color = Muted, fontSize = 12.sp)
            Spacer(Modifier.height(8.dp))
            Text(value, color = Txt, fontSize = 22.sp, fontWeight = FontWeight.Bold)
            Spacer(Modifier.height(5.dp))
            Text(detail, color = if (positive) Green else Red, fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
        }
    }
}

@Composable
fun DashboardScreen(health: ApiHealth?, accounts: List<AccountInfo>, market: MarketTickInfo?, risk: RiskSnapshotInfo?, loading: Boolean, error: String?, padding: PaddingValues, onRefresh: () -> Unit) {
    LazyColumn(Modifier.fillMaxSize().padding(padding), contentPadding = PaddingValues(20.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
        item {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                Header("Golden Mind AI", "AI Trading & Risk Control System")
                IconButton(onClick = onRefresh) { Icon(Icons.Default.Refresh, "Refresh", tint = Txt) }
            }
        }
        error?.let { msg -> item { Surface(shape = RoundedCornerShape(16.dp), color = Color(0xFF2A1820)) {
            Text(msg, color = Red, fontSize = 12.sp, modifier = Modifier.padding(14.dp))
        } } }
        item {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                StatCard("BTCUSDT", market?.let { "$" + "%.2f".format(java.util.Locale.US, it.price) } ?: "—",
                    if (market != null) "LIVE • spread %.3f%%".format(java.util.Locale.US, market.spreadPct ?: 0.0) else "Market unavailable")
                StatCard("Equity", risk?.let { "$" + "%.2f".format(java.util.Locale.US, it.equity) } ?: "—",
                    if (risk != null) "Daily loss %.2f%%".format(java.util.Locale.US, risk.dailyLossPct) else "Risk unavailable",
                    positive = (risk?.dailyLossPct ?: 0.0) < 3.0)
            }
        }
        item {
            Surface(shape = RoundedCornerShape(24.dp), color = Card) {
                Column(Modifier.padding(20.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Box(
                            Modifier.size(46.dp).clip(CircleShape)
                                .background(Amber.copy(alpha = .10f)),
                            contentAlignment = Alignment.Center
                        ) {
                            Icon(Icons.Default.Bolt, null, tint = Amber, modifier = Modifier.size(27.dp))
                        }
                        Spacer(Modifier.width(12.dp))
                        Column(Modifier.weight(1f)) {
                            Text("Abdurrohman", color = Txt, fontWeight = FontWeight.Bold, fontSize = 15.sp)
                            Text("Pro • GM-001", color = Muted, fontSize = 10.sp)
                        }
                        Box(Modifier.clip(RoundedCornerShape(20.dp)).background(Green.copy(alpha = .12f)).padding(horizontal = 10.dp, vertical = 5.dp)) {
                            Text("ONLINE", color = Green, fontSize = 9.sp, fontWeight = FontWeight.Bold)
                        }
                    }
                    Spacer(Modifier.height(16.dp))
                    Text("Backend status", color = Muted, fontSize = 11.sp)
                    Spacer(Modifier.height(7.dp))
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Box(Modifier.size(10.dp).clip(CircleShape).background(if (health?.status == "ok") Green else Amber))
                        Spacer(Modifier.width(10.dp))
                        Text(health?.status?.uppercase() ?: if (loading) "CONNECTING…" else "OFFLINE", color = Txt, fontWeight = FontWeight.Bold)
                    }
                    Spacer(Modifier.height(14.dp))
                    StatusLine("Mode", health?.tradingMode ?: "TESTNET", Amber)
                    StatusLine("Connected accounts", (health?.accounts ?: accounts.size).toString(), Green)
                    StatusLine("Bot", if (health?.botEnabled == true) "RUNNING" else "STOPPED", if (health?.botEnabled == true) Green else Muted)
                    StatusLine("Broker state", if (health?.accountConfirmed == true) "RECONCILED" else "UNCONFIRMED", if (health?.accountConfirmed == true) Green else Amber)
                }
            }
        }
        item {
            Surface(shape = RoundedCornerShape(24.dp), color = Card) {
                Column(Modifier.padding(20.dp)) {
                    Text("Xavfsizlik holati", color = Muted, fontSize = 12.sp)
                    Spacer(Modifier.height(8.dp))
                    StatusLine("Execution mode", health?.tradingMode ?: "UNKNOWN", Amber)
                    StatusLine("Broker connections", if (accounts.isEmpty()) "None" else accounts.size.toString() + " connected", Green)
                    StatusLine("Broker secrets", "Server-side only", Blue)
                    StatusLine("Kill switch", if (health?.killSwitch == true) "ACTIVE" else "READY", if (health?.killSwitch == true) Red else Green)
                }
            }
        }
        item {
            Surface(shape = RoundedCornerShape(22.dp), color = Color(0xFF111C2E)) {
                Row(Modifier.fillMaxWidth().padding(18.dp), verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Default.Security, null, tint = Blue)
                    Spacer(Modifier.width(12.dp))
                    Column {
                        Text("Live values only", color = Txt, fontWeight = FontWeight.Bold)
                        Text("Unavailable P&L and win-rate values are not fabricated.", color = Muted, fontSize = 11.sp)
                    }
                }
            }
        }
    }
}

@Composable
fun StatusLine(label: String, value: String, color: Color) {
    Row(Modifier.fillMaxWidth().padding(vertical = 7.dp), verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.size(8.dp).clip(CircleShape).background(color))
        Spacer(Modifier.width(10.dp))
        Text(label, color = Muted, modifier = Modifier.weight(1f), fontSize = 13.sp)
        Text(value, color = Txt, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
    }
}

@Composable
fun TradeScreen(padding: PaddingValues, api: GoldenMindApi, accounts: List<AccountInfo>) {
    var side by remember { mutableStateOf("BUY") }
    var symbol by remember { mutableStateOf("BTCUSDT") }
    var quantity by remember { mutableStateOf("0.001") }
    var busy by remember { mutableStateOf(false) }
    var result by remember { mutableStateOf<String?>(null) }

    LazyColumn(
        Modifier.fillMaxSize().padding(padding),
        contentPadding = PaddingValues(20.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp)
    ) {
        item {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Header("Savdolar", "TESTNET order console")
                }
                Text("LIVE", color = Green, fontSize = 9.sp, fontWeight = FontWeight.Bold)
            }
        }
        item {
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                listOf("BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT").forEach { pair ->
                    FilterChip(
                        selected = symbol == pair,
                        onClick = { symbol = pair },
                        label = { Text(pair) }
                    )
                }
            }
        }
        item {
            Surface(shape = RoundedCornerShape(24.dp), color = Card) {
                Column(Modifier.padding(20.dp)) {
                    Text("Order side", color = Muted, fontSize = 12.sp)
                    Spacer(Modifier.height(10.dp))
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        Button(
                            { side = "BUY" },
                            Modifier.weight(1f),
                            colors = ButtonDefaults.buttonColors(containerColor = if (side == "BUY") Green else Card2)
                        ) { Text("BUY") }
                        Button(
                            { side = "SELL" },
                            Modifier.weight(1f),
                            colors = ButtonDefaults.buttonColors(containerColor = if (side == "SELL") Red else Card2)
                        ) { Text("SELL") }
                    }
                    Spacer(Modifier.height(18.dp))
                    OutlinedTextField(
                        quantity,
                        { quantity = it },
                        Modifier.fillMaxWidth(),
                        label = { Text("Quantity") },
                        singleLine = true
                    )
                    Spacer(Modifier.height(12.dp))
                    Text("MARKET order", color = Muted, fontSize = 12.sp)
                    Spacer(Modifier.height(18.dp))
                    Button(
                        onClick = {
                            val account = accounts.firstOrNull { it.enabled }
                            val qty = quantity.toDoubleOrNull()
                            if (account == null || qty == null || qty <= 0) {
                                result = "No enabled account or invalid quantity"
                            } else {
                                busy = true
                                result = null
                                Thread {
                                    try {
                                        val order = api.placeMarketOrder(
                                            account.accountId,
                                            "GMAI-ANDROID-" + UUID.randomUUID().toString().replace("-", "").take(20),
                                            symbol,
                                            side,
                                            qty
                                        )
                                        android.os.Handler(android.os.Looper.getMainLooper()).post {
                                            busy = false
                                            result = order.status + ": " + order.side + " " + order.quantity + " " + order.symbol
                                        }
                                    } catch (e: Exception) {
                                        android.os.Handler(android.os.Looper.getMainLooper()).post {
                                            busy = false
                                            result = "Order rejected: " + (e.message ?: "unknown error")
                                        }
                                    }
                                }.start()
                            }
                        },
                        modifier = Modifier.fillMaxWidth(),
                        enabled = !busy && accounts.any { it.enabled } && quantity.toDoubleOrNull()?.let { it > 0 } == true,
                        shape = RoundedCornerShape(14.dp),
                        content = {
                            Text(if (busy) "SENDING…" else "SEND TESTNET/PAPER ORDER")
                        }
                    )
                    result?.let {
                        Spacer(Modifier.height(12.dp))
                        Text(it, color = if (it.startsWith("Order rejected")) Red else Green, fontSize = 12.sp)
                    }
                }
            }
        }
        item {
            Text(
                "Orders are routed through the backend risk and execution gates. LIVE remains disabled by default.",
                color = Muted,
                fontSize = 12.sp
            )
        }
    }
}
@Composable
fun RobotScreen(padding: PaddingValues, api: GoldenMindApi) {
    var status by remember { mutableStateOf<BotStatusInfo?>(null) }
    var busy by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(Unit) {
        val result = withContext(Dispatchers.IO) { runCatching { api.botStatus() } }
        result.onSuccess { status = it }
            .onFailure { message = "Bot status unavailable: " + (it.message ?: "unknown error") }
    }

    fun setBot(enabled: Boolean) {
        if (busy) return
        busy = true
        message = null
        Thread {
            try {
                if (enabled) api.startBot() else api.stopBot()
                val fresh = api.botStatus()
                android.os.Handler(android.os.Looper.getMainLooper()).post {
                    status = fresh
                    busy = false
                    message = if (enabled) "Bot started in ${fresh.tradingMode}." else "Bot stopped safely."
                }
            } catch (e: Exception) {
                android.os.Handler(android.os.Looper.getMainLooper()).post {
                    busy = false
                    message = "Command rejected: " + (e.message ?: "unknown error")
                }
            }
        }.start()
    }

    LazyColumn(Modifier.fillMaxSize().padding(padding), contentPadding = PaddingValues(20.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
        item {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Header("Savdo boti", "Avtomatik savdo va xavfsizlik nazorati", Modifier.weight(1f))
                val enabled = status?.enabled == true
                Box(Modifier.clip(RoundedCornerShape(20.dp)).background((if (enabled) Green else Muted).copy(alpha=.12f)).padding(horizontal=10.dp, vertical=6.dp)) {
                    Text(if (enabled) "RUNNING" else "STOPPED", color = if (enabled) Green else Muted, fontSize = 9.sp, fontWeight = FontWeight.Bold)
                }
            }
        }
        item {
            Surface(shape = RoundedCornerShape(24.dp), color = Card) {
                Column(Modifier.padding(20.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text("Adaptive scalping engine", fontWeight = FontWeight.Bold)
                            Text("${status?.tradingMode ?: "TESTNET"} • guarded execution", color = Muted, fontSize = 12.sp)
                        }
                        Switch(
                            checked = status?.enabled == true,
                            onCheckedChange = { setBot(it) },
                            enabled = !busy && status?.accountConfirmed == true && status?.killSwitch != true
                        )
                    }
                    if (busy) {
                        Spacer(Modifier.height(10.dp))
                        LinearProgressIndicator(Modifier.fillMaxWidth())
                    }
                    HorizontalDivider(Modifier.padding(vertical = 16.dp), color = Card2)
                    SettingRow("Account state", if (status?.accountConfirmed == true) "RECONCILED" else "UNCONFIRMED")
                    SettingRow("Execution gate", if (status?.killSwitch == true) "KILL SWITCH" else "ARMED")
                    SettingRow("Opportunity Radar", "9 strategy families • signal-gated")
                    SettingRow("Trade quota", "Yo‘q • faqat sifatli signal")
                    SettingRow("Loss cooldown", "4 zarar → 90 soniya")
                    SettingRow("Max spread", "0.08%")
                    SettingRow("Data freshness", "2.0 sec")
                }
            }
        }
        message?.let { msg ->
            item {
                Surface(shape = RoundedCornerShape(16.dp), color = if (msg.startsWith("Command rejected")) Color(0xFF2A1820) else Color(0xFF11251F)) {
                    Text(msg, color = if (msg.startsWith("Command rejected")) Red else Green, fontSize = 12.sp, modifier = Modifier.padding(14.dp))
                }
            }
        }
        item {
            Surface(shape = RoundedCornerShape(22.dp), color = Color(0xFF111C2E)) {
                Column(Modifier.padding(18.dp)) {
                    Text("Safety rule", color = Blue, fontWeight = FontWeight.Bold)
                    Spacer(Modifier.height(7.dp))
                    Text("The engine never trades just to hit a trade-count target. Signals, reconciliation, spread, freshness and risk gates remain mandatory.", color = Muted, fontSize = 12.sp)
                }
            }
        }
    }
}

@Composable
fun SettingRow(label: String, value: String) {
    Row(Modifier.fillMaxWidth().padding(vertical = 8.dp)) {
        Text(label, color = Muted, modifier = Modifier.weight(1f), fontSize = 13.sp)
        Text(value, color = Txt, fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
    }
}

@Composable
fun MarketScreen(padding: PaddingValues, api: GoldenMindApi) {
    val symbols = listOf("BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT")
    var ticks by remember { mutableStateOf<Map<String, MarketTickInfo>>(emptyMap()) }
    var error by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(Unit) {
        while (isActive) {
            val result = withContext(Dispatchers.IO) {
                buildMap {
                    symbols.forEach { symbol ->
                        runCatching { api.market(symbol) }.onSuccess { put(symbol, it) }
                    }
                }
            }
            ticks = result
            error = if (result.isEmpty()) "Market data unavailable" else null
            delay(5000)
        }
    }

    LazyColumn(Modifier.fillMaxSize().padding(padding), contentPadding = PaddingValues(20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item { Header("Bozor", "Real-time Binance market snapshot") }
        error?.let { msg ->
            item {
                Surface(shape = RoundedCornerShape(16.dp), color = Color(0xFF2A1820)) {
                    Text(msg, color = Red, fontSize = 12.sp, modifier = Modifier.padding(14.dp))
                }
            }
        }
        items(symbols) { symbol ->
            val tick = ticks[symbol]
            Surface(shape = RoundedCornerShape(20.dp), color = Card) {
                Row(Modifier.fillMaxWidth().padding(18.dp), verticalAlignment = Alignment.CenterVertically) {
                    Box(Modifier.size(42.dp).clip(CircleShape).background(Amber.copy(alpha=.10f)), contentAlignment = Alignment.Center) {
                        Icon(Icons.Default.ShowChart, null, tint = Amber)
                    }
                    Spacer(Modifier.width(12.dp))
                    Column(Modifier.weight(1f)) {
                        Text(symbol, color = Txt, fontWeight = FontWeight.Bold)
                        Text(
                            if (tick != null) "Spread %.3f%% • LIVE".format(java.util.Locale.US, tick.spreadPct ?: 0.0) else "Waiting for price…",
                            color = Muted, fontSize = 11.sp
                        )
                    }
                    Column(horizontalAlignment = Alignment.End) {
                        Text(
                            tick?.let { "$" + "%.2f".format(java.util.Locale.US, it.price) } ?: "—",
                            color = Txt, fontWeight = FontWeight.Bold, fontSize = 18.sp
                        )
                        Text(if (tick != null) "LIVE" else "OFFLINE", color = if (tick != null) Green else Red, fontSize = 9.sp, fontWeight = FontWeight.Bold)
                    }
                }
            }
        }
        item {
            Text("Prices are read from the backend; the app does not invent unavailable market values.", color = Muted, fontSize = 11.sp)
        }
    }
}

@Composable
fun AccountsScreen(accounts: List<AccountInfo>, api: GoldenMindApi, padding: PaddingValues) {
    LazyColumn(Modifier.fillMaxSize().padding(padding), contentPadding = PaddingValues(20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item { Header("Bozor", "Marketlar va kuzatuv") }
        if (accounts.isEmpty()) item { Text("No accounts returned by backend.", color = Muted, fontSize = 13.sp) }
        items(accounts, key = { it.accountId }) { account ->
            var state by remember(account.accountId) { mutableStateOf<AccountState?>(null) }
            var error by remember(account.accountId) { mutableStateOf<String?>(null) }
            LaunchedEffect(account.accountId) {
                Thread {
                    try {
                        val s = api.state(account.accountId)
                        android.os.Handler(android.os.Looper.getMainLooper()).post { state = s }
                    } catch (e: Exception) {
                        android.os.Handler(android.os.Looper.getMainLooper()).post { error = e.message }
                    }
                }.start()
            }
            Surface(shape = RoundedCornerShape(20.dp), color = Card) {
                Column(Modifier.padding(18.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Box(Modifier.size(44.dp).clip(CircleShape).background(if (account.enabled) Green.copy(alpha=.15f) else Red.copy(alpha=.15f)), contentAlignment = Alignment.Center) {
                            Icon(Icons.Default.AccountBalance, null, tint = if (account.enabled) Green else Red)
                        }
                        Spacer(Modifier.width(14.dp))
                        Column(Modifier.weight(1f)) {
                            Text(account.accountId, color = Txt, fontWeight = FontWeight.Bold)
                            Text(account.broker + " • " + account.mode, color = Muted, fontSize = 12.sp)
                        }
                        Text(if (account.enabled) "ENABLED" else "DISABLED", color = if (account.enabled) Green else Red, fontSize = 10.sp, fontWeight = FontWeight.Bold)
                    }
                    Spacer(Modifier.height(12.dp))
                    Text("State: " + if (state?.confirmed == true) "RECONCILED" else "UNCONFIRMED",
                        color = if (state?.confirmed == true) Green else Amber, fontSize = 11.sp, fontWeight = FontWeight.Bold)
                    state?.balances?.entries?.take(3)?.forEach { (asset, value) ->
                        SettingRow(asset, "%.6f".format(java.util.Locale.US, value))
                    }
                    error?.let { Text(it, color = Red, fontSize = 10.sp) }
                }
            }
        }
    }
}

@Composable
fun RiskScreen(padding: PaddingValues, api: GoldenMindApi) {
    var busy by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf<String?>(null) }
    var botStatus by remember { mutableStateOf<BotStatusInfo?>(null) }
    var allocation by remember { mutableStateOf<CapitalAllocationInfo?>(null) }
    var allocationUsdt by remember { mutableStateOf("") }
    var allocationPct by remember { mutableStateOf("") }
    var confirmChange by remember { mutableStateOf(false) }

    fun refreshRiskData() {
        Thread {
            val status = runCatching { api.botStatus() }.getOrNull()
            val capital = runCatching { api.capitalAllocation() }.getOrNull()
            android.os.Handler(android.os.Looper.getMainLooper()).post {
                botStatus = status
                allocation = capital
            }
        }.start()
    }

    LaunchedEffect(Unit) { refreshRiskData() }

    LazyColumn(
        Modifier.fillMaxSize().padding(padding),
        contentPadding = PaddingValues(20.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp)
    ) {
        item { Header("Risk Center", "Kapitalni himoyalash va savdo xavfsizligi") }
        item {
            Surface(shape = RoundedCornerShape(24.dp), color = Card) {
                Column(Modifier.padding(20.dp)) {
                    Text("Configured limits", color = Muted, fontSize = 12.sp)
                    Spacer(Modifier.height(8.dp))
                    SettingRow("Daily loss limit", "1.50%")
                    SettingRow("Risk / trade", "0.25%")
                    SettingRow("Max positions", "15 (risk-gated)")
                    SettingRow("Kill switch", if (botStatus?.killSwitch == true) "ACTIVE" else "READY")
                    SettingRow("Bot state", if (botStatus?.enabled == true) "RUNNING" else "STOPPED")
                    SettingRow("State reconciliation", "Required before execution")
                }
            }
        }
        item {
            Surface(shape = RoundedCornerShape(24.dp), color = Card) {
                Column(Modifier.padding(18.dp), verticalArrangement = Arrangement.spacedBy(9.dp)) {
                    Text("CAPITAL ALLOCATION", color = Amber, fontWeight = FontWeight.ExtraBold, fontSize = 16.sp)
                    Text("Robot ishlatishi mumkin bo‘lgan mablag‘ni belgilang. Qolgan qismi himoyalangan zaxira bo‘lib qoladi.", color = Muted, fontSize = 12.sp)
                    if (allocation?.configured == true) {
                        val a = allocation!!
                        SettingRow("Hisob equity", "$" + "%.2f".format(java.util.Locale.US, a.equity))
                        SettingRow("Savdo budjeti", "$" + "%.2f".format(java.util.Locale.US, a.allocatedBudget))
                        SettingRow("Himoyalangan zaxira", "$" + "%.2f".format(java.util.Locale.US, a.protectedReserve))
                        SettingRow("Band qilingan", "$" + "%.2f".format(java.util.Locale.US, a.reservedNotional))
                        SettingRow("Pozitsiyalarda", "$" + "%.2f".format(java.util.Locale.US, a.deployedNotional))
                        SettingRow("Yangi savdo uchun", "$" + "%.2f".format(java.util.Locale.US, a.availableBudget))
                        SettingRow("Ajratilgan ulush", "%.1f%%".format(java.util.Locale.US, a.allocationPct))
                    } else {
                        Text("Kapital taqsimoti hali sozlanmagan. Hisob Binance bilan sinxronlangan bo‘lishi kerak.", color = Amber, fontSize = 12.sp)
                    }
                    OutlinedTextField(
                        value = allocationUsdt,
                        onValueChange = { allocationUsdt = it.filter { ch -> ch.isDigit() || ch == '.' }; allocationPct = "" },
                        modifier = Modifier.fillMaxWidth(),
                        label = { Text("Savdo budjeti (USDT)") },
                        singleLine = true
                    )
                    OutlinedTextField(
                        value = allocationPct,
                        onValueChange = { allocationPct = it.filter { ch -> ch.isDigit() || ch == '.' }; allocationUsdt = "" },
                        modifier = Modifier.fillMaxWidth(),
                        label = { Text("Yoki equity foizi (1–100%)") },
                        singleLine = true
                    )
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Checkbox(checked = confirmChange, onCheckedChange = { confirmChange = it })
                        Text("Mavjud budjetni o‘zgartirishga roziman", color = Muted, fontSize = 11.sp)
                    }
                    Button(
                        onClick = {
                            val amount = allocationUsdt.toDoubleOrNull()
                            val pct = allocationPct.toDoubleOrNull()
                            if ((amount == null) == (pct == null)) {
                                message = "USDT miqdori yoki foizdan faqat bittasini kiriting."
                            } else {
                                busy = true
                                message = null
                                Thread {
                                    try {
                                        val saved = api.setCapitalAllocation(
                                            amountUsdt = amount,
                                            percentage = pct,
                                            confirmChange = confirmChange
                                        )
                                        android.os.Handler(android.os.Looper.getMainLooper()).post {
                                            allocation = saved
                                            allocationUsdt = ""
                                            allocationPct = ""
                                            confirmChange = false
                                            busy = false
                                            message = "Kapital taqsimoti saqlandi."
                                        }
                                    } catch (e: Exception) {
                                        android.os.Handler(android.os.Looper.getMainLooper()).post {
                                            busy = false
                                            message = "Saqlash amalga oshmadi: " + (e.message ?: "xatolik")
                                        }
                                    }
                                }.start()
                            }
                        },
                        modifier = Modifier.fillMaxWidth().height(48.dp),
                        enabled = !busy,
                        colors = ButtonDefaults.buttonColors(containerColor = Blue),
                        shape = RoundedCornerShape(14.dp)
                    ) { Text(if (busy) "SAQLANMOQDA…" else "KAPITALNI SAQLASH", fontWeight = FontWeight.Bold) }
                    Text("Budjetni kamaytirish ochiq pozitsiyalar va band qilingan mablag‘dan past bo‘lishi mumkin emas.", color = Muted, fontSize = 10.sp)
                }
            }
        }
        item {
            Button(
                onClick = {
                    busy = true
                    message = null
                    Thread {
                        try {
                            api.resetKillSwitch()
                            val fresh = api.botStatus()
                            android.os.Handler(android.os.Looper.getMainLooper()).post {
                                botStatus = fresh
                                busy = false
                                message = "Kill switch reset. Bot remains stopped until manually started."
                            }
                        } catch (e: Exception) {
                            android.os.Handler(android.os.Looper.getMainLooper()).post {
                                busy = false
                                message = "Reset failed: " + (e.message ?: "unknown error")
                            }
                        }
                    }.start()
                },
                modifier = Modifier.fillMaxWidth().height(50.dp),
                enabled = !busy,
                colors = ButtonDefaults.buttonColors(containerColor = Blue),
                shape = RoundedCornerShape(14.dp)
            ) { Text(if (busy) "RESETTING…" else "RESET KILL SWITCH", fontWeight = FontWeight.ExtraBold) }
        }
        item {
            Button(
                onClick = {
                    busy = true
                    message = null
                    Thread {
                        try {
                            api.emergencyStop()
                            android.os.Handler(android.os.Looper.getMainLooper()).post {
                                busy = false
                                message = "Emergency stop activated."
                            }
                        } catch (e: Exception) {
                            android.os.Handler(android.os.Looper.getMainLooper()).post {
                                busy = false
                                message = "Emergency stop failed: " + (e.message ?: "unknown error")
                            }
                        }
                    }.start()
                },
                modifier = Modifier.fillMaxWidth().height(54.dp),
                enabled = !busy,
                colors = ButtonDefaults.buttonColors(containerColor = Red),
                shape = RoundedCornerShape(16.dp)
            ) {
                Icon(Icons.Default.Warning, null)
                Spacer(Modifier.width(8.dp))
                Text(if (busy) "STOPPING…" else "EMERGENCY STOP", fontWeight = FontWeight.ExtraBold)
            }
        }
        message?.let { item { Text(it, color = if (it.contains("failed", true) || it.contains("amalga oshmadi")) Red else Green, fontSize = 12.sp) } }
    }
}
