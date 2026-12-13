package com.goldenmind.ai

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.platform.LocalContext

private val HubBg = Color(0xFF050812)
private val HubCard = Color(0xFF0D1628)
private val HubMuted = Color(0xFFA9B4C7)
private val HubAmber = Color(0xFFFFC62E)
private val HubGreen = Color(0xFF31D49B)
private val HubRed = Color(0xFFFF6B78)
private val HubBlue = Color(0xFF6E8CFF)

@Composable
fun LocalTradingMenuScreen(onOpenScalp: () -> Unit, onOpenPaper: () -> Unit) {
    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(18.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
        item {
            Column(verticalArrangement = Arrangement.spacedBy(5.dp)) {
                Text("GOLDEN MIND AI", color = HubAmber, fontSize = 24.sp, fontWeight = FontWeight.ExtraBold)
                Text("Trading markazi • ish rejimini tanlang", color = HubMuted, fontSize = 12.sp)
            }
        }
        item { ModuleCard("SCALPING", "Tezkor bozor kuzatuvi va virtual PAPER savdo", "Binance Spot • fon rejimi • qo‘lda savdo ruxsati", Icons.Default.Bolt, HubAmber, onOpenScalp) }
        item { ModuleCard("PAPER TRADING", "Strategiyalarni virtual balansda sinash", "Telefon xotirasida saqlanadigan alohida PAPER hisob", Icons.Default.AccountBalanceWallet, HubGreen, onOpenPaper) }
        item {
            Surface(color = HubCard, shape = RoundedCornerShape(18.dp)) {
                Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Default.Timeline, null, tint = HubBlue)
                        Spacer(Modifier.width(9.dp))
                        Text("UZOQ MUDDATLI INVESTITSIYA", color = Color.White, fontWeight = FontWeight.Bold, fontSize = 13.sp)
                        Spacer(Modifier.weight(1f))
                        Surface(color = HubBlue.copy(alpha = .13f), shape = RoundedCornerShape(20.dp)) {
                            Text("KEYINROQ", color = HubBlue, fontSize = 9.sp, modifier = Modifier.padding(horizontal = 8.dp, vertical = 5.dp))
                        }
                    }
                    Text("Swing trading, position trading va portfel boshqaruvi modullarini keyinchalik qo‘shish uchun tayyor.", color = HubMuted, fontSize = 11.sp)
                }
            }
        }
        item {
            Surface(color = HubCard, shape = RoundedCornerShape(16.dp)) {
                Column(Modifier.padding(15.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text("XAVFSIZLIK", color = HubAmber, fontWeight = FontWeight.Bold, fontSize = 12.sp)
                    Text("Mavjud robotlar PAPER rejimida ishlaydi. LIVE order yuborish bu menyu orqali yoqilmaydi.", color = HubMuted, fontSize = 11.sp)
                }
            }
        }
    }
}

@Composable
private fun ModuleCard(title: String, description: String, detail: String, icon: androidx.compose.ui.graphics.vector.ImageVector, accent: Color, onClick: () -> Unit) {
    Surface(color = HubCard, shape = RoundedCornerShape(20.dp), modifier = Modifier.fillMaxWidth().clickable(onClick = onClick)) {
        Column(Modifier.padding(17.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(icon, null, tint = accent, modifier = Modifier.size(26.dp))
                Spacer(Modifier.width(10.dp))
                Text(title, color = Color.White, fontWeight = FontWeight.ExtraBold, fontSize = 15.sp)
                Spacer(Modifier.weight(1f))
                Icon(Icons.Default.ChevronRight, null, tint = accent)
            }
            Text(description, color = Color.White, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
            Text(detail, color = HubMuted, fontSize = 11.sp)
            Text("OCHISH", color = accent, fontSize = 10.sp, fontWeight = FontWeight.Bold)
        }
    }
}

@Composable
fun LocalExchangeScreen(onOpenBinance: () -> Unit) {
    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(18.dp), verticalArrangement = Arrangement.spacedBy(13.dp)) {
        item {
            Column(verticalArrangement = Arrangement.spacedBy(5.dp)) {
                Text("BIRJALAR VA BROKERLAR", color = HubAmber, fontSize = 22.sp, fontWeight = FontWeight.ExtraBold)
                Text("Savdo hisoblarini ulash va boshqarish", color = HubMuted, fontSize = 12.sp)
            }
        }
        item {
            Surface(color = HubCard, shape = RoundedCornerShape(18.dp), modifier = Modifier.fillMaxWidth().clickable(onClick = onOpenBinance)) {
                Row(Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Default.CurrencyBitcoin, null, tint = HubAmber, modifier = Modifier.size(30.dp))
                    Spacer(Modifier.width(12.dp))
                    Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Text("Binance Spot", color = Color.White, fontWeight = FontWeight.Bold)
                        Text("TESTNET API ulanishi va hisob holati", color = HubMuted, fontSize = 11.sp)
                    }
                    Text("ULASH", color = HubGreen, fontWeight = FontWeight.Bold, fontSize = 10.sp)
                    Icon(Icons.Default.ChevronRight, null, tint = HubMuted)
                }
            }
        }
        listOf("Interactive Brokers" to "IBKR • keyingi integratsiya", "Bybit" to "Keyingi integratsiya", "OKX" to "Keyingi integratsiya").forEach { (name, detail) ->
            item {
                Surface(color = HubCard, shape = RoundedCornerShape(16.dp)) {
                    Row(Modifier.fillMaxWidth().padding(15.dp), verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Default.AccountBalance, null, tint = HubBlue)
                        Spacer(Modifier.width(11.dp))
                        Column(Modifier.weight(1f)) {
                            Text(name, color = Color.White, fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                            Text(detail, color = HubMuted, fontSize = 10.sp)
                        }
                        Text("KEYINROQ", color = HubBlue, fontSize = 9.sp, fontWeight = FontWeight.Bold)
                    }
                }
            }
        }
        item {
            Surface(color = Color(0xFF302313), shape = RoundedCornerShape(14.dp)) {
                Text("API kalitlarida withdrawal/pul yechish ruxsati hech qachon talab qilinmaydi. Hozirgi Binance ulanish ekrani TESTNET uchun.", color = HubAmber, fontSize = 11.sp, modifier = Modifier.padding(14.dp))
            }
        }
    }
}

private data class StrategyInfo(val id: String, val name: String, val category: String, val summary: String, val mechanics: String, val parameters: String, val risk: String)

@Composable
fun StrategyHubScreen() {
    val context = LocalContext.current
    val strategies = listOf(
        StrategyInfo(StrategySettings.SCALP_MOMENTUM, "Momentum + Order Book Imbalance", "SCALPING • PAPER",
            "Qisqa muddatli narx tezligi va order-book xaridor/sotuvchi nisbatini tekshiradi.",
            "Robot Binance Spot bookTicker ma’lumotlarini kuzatadi. Narx momentum ijobiy bo‘lsa va bid hajmi ask hajmidan ustun bo‘lsa BUY nomzodi hosil qiladi. Spread va cooldown filtrlari ham tekshiriladi. Pozitsiya ochilgach stop, take-profit yoki momentum teskari aylanishi chiqish signali bo‘ladi.",
            "Momentum ≥ 0.005%; bid ulushi ≥ 52%; spread ≤ 0.08%; har bir symbol uchun kamida 10 soniya cooldown.",
            "Risk boshqaruvi: har savdoga 0.25% risk budjeti, kunlik zarar limiti 1.5%, ketma-ket 4 zarar bo‘lsa pauza. Faqat virtual PAPER."),
        StrategyInfo(StrategySettings.PAPER_EMA, "EMA 9 / EMA 21 Crossover", "PAPER • TELEFON",
            "1 daqiqalik yopilgan shamlar asosida tez EMA sekin EMA ni kesib o‘tishini aniqlaydi.",
            "EMA 9 EMA 21 dan yuqoriga kesib o‘tsa PAPER BUY, pastga kesib o‘tsa ochiq virtual pozitsiya yopiladi. Faqat yangi yopilgan sham ko‘riladi.",
            "1m candles; EMA 9 va EMA 21; pozitsiya limiti 10 USDT; komissiya 0.1% va slippage 0.05%.",
            "Virtual hisob 3% pasaysa robot savdoni to‘xtatadi. Haqiqiy order yuborilmaydi."),
        StrategyInfo(StrategySettings.AI_INTELLIGENCE, "AI Multi-Indicator Market Analysis", "TAHLIL • SIGNAL",
            "Bir nechta indikatorni birlashtirib BUY CANDIDATE, SELL / AVOID yoki WAIT holatini chiqaradi.",
            "EMA 9/21/50 trendni, RSI 14 momentumni, MACD kesishuvni, Bollinger Bands diapazonni, ATR o‘zgaruvchanlikni va hajm nisbati bozor faolligini baholaydi.",
            "EMA 9, 21, 50; RSI 14; MACD; Bollinger 20/2; ATR 14; volume ratio. 1m, 5m, 15m, 1h va 4h interval.",
            "Bu modul tahlil va backtest uchun; o‘zi order yubormaydi.")
    )
    var enabled by remember { mutableStateOf(strategies.associate { it.id to StrategySettings.isEnabled(context, it.id) }) }
    var expanded by remember { mutableStateOf<String?>(null) }
    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(18.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item {
            Column(verticalArrangement = Arrangement.spacedBy(5.dp)) {
                Text("STRATEGIYALAR", color = HubAmber, fontSize = 22.sp, fontWeight = FontWeight.ExtraBold)
                Text("O‘ng tomondagi tugma bilan yoqing/o‘chiring. Nomini bossangiz tafsilotlari ochiladi.", color = HubMuted, fontSize = 11.sp)
            }
        }
        items(strategies.size) { index ->
            val item = strategies[index]
            val isOn = enabled[item.id] ?: true
            Surface(color = HubCard, shape = RoundedCornerShape(18.dp)) {
                Column(Modifier.fillMaxWidth().padding(15.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f).clickable { expanded = if (expanded == item.id) null else item.id }) {
                            Text(item.name, color = Color.White, fontWeight = FontWeight.Bold, fontSize = 13.sp)
                            Text(item.category, color = HubBlue, fontWeight = FontWeight.Bold, fontSize = 9.sp)
                        }
                        Switch(checked = isOn, onCheckedChange = { checked ->
                            StrategySettings.setEnabled(context, item.id, checked)
                            enabled = enabled + (item.id to checked)
                        })
                    }
                    Text(item.summary, color = HubMuted, fontSize = 11.sp, modifier = Modifier.clickable { expanded = if (expanded == item.id) null else item.id })
                    Text(if (isOn) "FAOL" else "O‘CHIRILGAN", color = if (isOn) HubGreen else HubRed, fontSize = 9.sp, fontWeight = FontWeight.Bold)
                    Text(if (expanded == item.id) "TAFSILOTLARNI YOPISH" else "STRATEGIYA QANDAY ISHLAYDI?", color = HubAmber, fontSize = 9.sp, fontWeight = FontWeight.Bold, modifier = Modifier.clickable { expanded = if (expanded == item.id) null else item.id })
                    if (expanded == item.id) {
                        HorizontalDivider(color = Color(0xFF334155))
                        Text("ISHLASH TAMOYILI", color = HubAmber, fontSize = 10.sp, fontWeight = FontWeight.Bold)
                        Text(item.mechanics, color = Color.White, fontSize = 11.sp)
                        Text("ASOSIY PARAMETRLAR", color = HubAmber, fontSize = 10.sp, fontWeight = FontWeight.Bold)
                        Text(item.parameters, color = HubMuted, fontSize = 11.sp)
                        Text("RISK VA CHEKLOVLAR", color = HubAmber, fontSize = 10.sp, fontWeight = FontWeight.Bold)
                        Text(item.risk, color = HubMuted, fontSize = 11.sp)
                    }
                }
            }
        }
        item { Text("O‘chirilgan strategiya yangi signal yoki PAPER kirishlarini bermaydi. Ochiq pozitsiyalarni boshqarish esa xavfsiz chiqish uchun davom etadi.", color = HubMuted, fontSize = 10.sp) }
    }
}

@Composable
fun LocalAccountScreen(onOpenExchange: () -> Unit) {
    val context = LocalContext.current
    val store = remember { BinanceCredentialStore(context) }
    var hasBinance by remember { mutableStateOf(store.hasCredentials()) }
    val version = remember {
        runCatching { context.packageManager.getPackageInfo(context.packageName, 0).versionName ?: "Noma’lum" }.getOrDefault("Noma’lum")
    }
    LaunchedEffect(Unit) { hasBinance = store.hasCredentials() }
    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(18.dp), verticalArrangement = Arrangement.spacedBy(13.dp)) {
        item {
            Column(verticalArrangement = Arrangement.spacedBy(5.dp)) {
                Text("AKKAUNT", color = HubAmber, fontSize = 22.sp, fontWeight = FontWeight.ExtraBold)
                Text("Profil, qurilma va ulanishlar holati", color = HubMuted, fontSize = 12.sp)
            }
        }
        item {
            Surface(color = HubCard, shape = RoundedCornerShape(20.dp)) {
                Column(Modifier.fillMaxWidth().padding(17.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Default.AccountCircle, null, tint = HubAmber, modifier = Modifier.size(34.dp))
                        Spacer(Modifier.width(11.dp))
                        Column {
                            Text("Golden Mind AI foydalanuvchisi", color = Color.White, fontWeight = FontWeight.Bold)
                            Text("Telefon rejimi • lokal boshqaruv", color = HubMuted, fontSize = 11.sp)
                        }
                    }
                    HorizontalDivider(color = Color(0xFF334155))
                    HubStatus("Ilova versiyasi", version, HubBlue)
                    HubStatus("Binance API", if (hasBinance) "Kalit saqlangan" else "Ulanmagan", if (hasBinance) HubGreen else HubMuted)
                    HubStatus("Savdo rejimi", "PAPER / TESTNET", HubAmber)
                    HubStatus("LIVE savdo", "Faollashtirilmagan", HubRed)
                }
            }
        }
        item {
            Surface(color = HubCard, shape = RoundedCornerShape(18.dp)) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(7.dp)) {
                    Text("XAVFSIZLIK", color = HubAmber, fontWeight = FontWeight.Bold)
                    Text("Binance kalitlari Android Keystore asosidagi shifrlangan xotirada saqlanadi. Withdrawal ruxsati talab qilinmaydi.", color = HubMuted, fontSize = 11.sp)
                    OutlinedButton(onClick = onOpenExchange, modifier = Modifier.fillMaxWidth()) { Text("BIRJA ULANISHLARINI BOSHQARISH") }
                }
            }
        }
    }
}

@Composable
private fun HubStatus(label: String, value: String, color: Color) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
        Text(label, color = HubMuted, fontSize = 12.sp)
        Text(value, color = color, fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
    }
}
