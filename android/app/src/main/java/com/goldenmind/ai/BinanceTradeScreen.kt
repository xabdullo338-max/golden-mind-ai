package com.goldenmind.ai

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.platform.LocalContext
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.util.Locale

@Composable
fun BinanceTradeScreen() {
    val context = LocalContext.current
    val store = remember { BinanceCredentialStore(context) }
    val client = remember { BinanceSpotClient(store) }
    val scope = rememberCoroutineScope()
    var symbol by remember { mutableStateOf("BTCUSDT") }
    var side by remember { mutableStateOf("BUY") }
    var amount by remember { mutableStateOf("10") }
    var confirmed by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var result by remember { mutableStateOf<SpotOrderResult?>(null) }
    var price by remember { mutableStateOf<Double?>(null) }

    val bg = Color(0xFF050812)
    val card = Color(0xFF0D1628)
    val muted = Color(0xFFA9B4C7)
    val amber = Color(0xFFFFC62E)
    val green = Color(0xFF31D49B)
    val red = Color(0xFFFF6B78)

    LaunchedEffect(symbol) {
        price = withContext(Dispatchers.IO) { runCatching { client.publicPrice(symbol) }.getOrNull() }
    }

    Column(
        Modifier.fillMaxSize().padding(18.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        Text("HAQIQIY SPOT SAVDO", color = amber, fontSize = 23.sp, fontWeight = FontWeight.ExtraBold)
        Text("Binance Spot • Market order • Futures/Margin yo‘q", color = muted, fontSize = 12.sp)
        Surface(color = card, shape = RoundedCornerShape(18.dp)) {
            Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text("Savdo juftligi", color = muted, fontSize = 12.sp)
                OutlinedTextField(
                    value = symbol,
                    onValueChange = { symbol = it.uppercase().filter { ch -> ch.isLetterOrDigit() }.take(16); result = null },
                    modifier = Modifier.fillMaxWidth(), singleLine = true,
                    label = { Text("Masalan BTCUSDT") }
                )
                Text(
                    price?.let { "Joriy narx: " + String.format(Locale.US, "%.6f", it) + " USDT" } ?: "Narx olinmoqda…",
                    color = Color.White, fontSize = 13.sp
                )
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    Button(
                        onClick = { side = "BUY"; confirmed = false; result = null },
                        modifier = Modifier.weight(1f),
                        colors = ButtonDefaults.buttonColors(containerColor = if (side == "BUY") green else Color(0xFF263449))
                    ) { Text("BUY", color = Color.Black, fontWeight = FontWeight.Bold) }
                    Button(
                        onClick = { side = "SELL"; confirmed = false; result = null },
                        modifier = Modifier.weight(1f),
                        colors = ButtonDefaults.buttonColors(containerColor = if (side == "SELL") red else Color(0xFF263449))
                    ) { Text("SELL", color = Color.Black, fontWeight = FontWeight.Bold) }
                }
                OutlinedTextField(
                    value = amount,
                    onValueChange = { amount = it.filter { ch -> ch.isDigit() || ch == '.' }.take(18); confirmed = false },
                    modifier = Modifier.fillMaxWidth(), singleLine = true,
                    label = { Text(if (side == "BUY") "Sotib olish summasi (USDT)" else "Sotish miqdori (BTC/ETH va h.k.)") }
                )
                Text(
                    if (side == "BUY") "BUY: USDT summasi bo‘yicha Market order yuboriladi."
                    else "SELL: tanlangan aktiv miqdori bo‘yicha Market order yuboriladi.",
                    color = muted, fontSize = 11.sp
                )
            }
        }
        Surface(color = Color(0xFF302313), shape = RoundedCornerShape(16.dp)) {
            Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("DIQQAT: BU HAQIQIY PUL BILAN SAVDO", color = amber, fontWeight = FontWeight.ExtraBold, fontSize = 12.sp)
                Text("Tasdiqlasangiz Binance hisobingizdan real BUY/SELL Market order yuboriladi. Market narxi o‘zgarishi, komissiya va slippage sababli natija kutilganidan farq qilishi mumkin. Bu robotning avtomatik savdosi emas — qo‘lda yuboriladigan order.", color = Color.White, fontSize = 11.sp)
                Row {
                    Checkbox(checked = confirmed, onCheckedChange = { confirmed = it }, colors = CheckboxDefaults.colors(checkedColor = amber))
                    Text("Haqiqiy order yuborilishini tushundim va tasdiqlayman.", color = Color.White, fontSize = 11.sp, modifier = Modifier.padding(top = 12.dp))
                }
                Button(
                    onClick = {
                        val parsed = amount.toDoubleOrNull()
                        if (!store.hasCredentials()) {
                            error = "Avval Binance bo‘limida API kalitlarini ulang."
                        } else if (!confirmed) {
                            error = "Order yuborishdan oldin tasdiqlash katagini belgilang."
                        } else if (parsed == null || parsed <= 0.0) {
                            error = "Miqdorni to‘g‘ri kiriting."
                        } else {
                            busy = true
                            error = null
                            result = null
                            scope.launch {
                                try {
                                    val response = withContext(Dispatchers.IO) {
                                        client.submitMarketOrder(symbol, side, parsed, liveConfirmed = true)
                                    }
                                    result = response
                                    confirmed = false
                                } catch (e: Exception) {
                                    error = e.message ?: "Order bajarilmadi."
                                } finally {
                                    busy = false
                                }
                            }
                        }
                    },
                    enabled = !busy && confirmed,
                    modifier = Modifier.fillMaxWidth().height(50.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = if (side == "BUY") green else red)
                ) {
                    Text(if (busy) "ORDER YUBORILMOQDA…" else "HAQIQIY $side ORDER YUBORISH", color = Color.Black, fontWeight = FontWeight.ExtraBold)
                }
            }
        }
        error?.let {
            Surface(color = Color(0xFF321A22), shape = RoundedCornerShape(12.dp)) {
                Text(it, color = red, modifier = Modifier.padding(12.dp), fontSize = 12.sp)
            }
        }
        result?.let { order ->
            Surface(color = Color(0xFF102A24), shape = RoundedCornerShape(16.dp)) {
                Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
                    Text("BINANCE ORDER JAVOBI", color = green, fontWeight = FontWeight.Bold)
                    Text("Order ID: ${order.orderId}", color = Color.White, fontSize = 12.sp)
                    Text("${order.symbol} • ${order.side} • ${order.status}", color = Color.White, fontSize = 12.sp)
                    Text("Bajarilgan miqdor: ${order.executedQuantity}", color = Color.White, fontSize = 12.sp)
                    Text("Quote miqdori: ${order.quoteQuantity} USDT", color = Color.White, fontSize = 12.sp)
                }
            }
        }
        Text("Hozircha robot avtomatik ravishda LIVE order yubormaydi. Avval PAPER sinovlari, risk nazorati va order lifecycle tekshiruvi yakunlanadi.", color = muted, fontSize = 10.sp)
    }
}
