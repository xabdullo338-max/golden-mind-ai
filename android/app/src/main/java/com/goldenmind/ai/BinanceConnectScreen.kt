package com.goldenmind.ai

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CloudOff
import androidx.compose.material.icons.filled.DeleteOutline
import androidx.compose.material.icons.filled.Link
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.platform.LocalContext
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.util.Locale

@Composable
fun BinanceConnectScreen() {
    val context = LocalContext.current
    val store = remember { BinanceCredentialStore(context) }
    val client = remember { BinanceSpotClient(store) }
    val scope = rememberCoroutineScope()
    var apiKey by remember { mutableStateOf("") }
    var secretKey by remember { mutableStateOf("") }
    var saved by remember { mutableStateOf(store.hasCredentials()) }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var info by remember { mutableStateOf<String?>(null) }
    var snapshot by remember { mutableStateOf<SpotAccountSnapshot?>(null) }

    val bg = Color(0xFF050812)
    val card = Color(0xFF0D1628)
    val muted = Color(0xFFA9B4C7)
    val green = Color(0xFF31D49B)
    val amber = Color(0xFFFFC62E)
    val red = Color(0xFFFF6B78)

    fun connect() {
        if (apiKey.isBlank() || secretKey.isBlank()) {
            error = "API Key va Secret Key ikkalasini ham kiriting."
            return
        }
        busy = true
        error = null
        info = null
        scope.launch {
            try {
                val result = withContext(Dispatchers.IO) {
                    store.save(apiKey, secretKey)
                    val account = client.accountSnapshot()
                    if (account.canWithdraw) {
                        store.clear()
                        throw BinanceSpotException(
                            "XAVFSIZLIK: API kalitida pul yechish ruxsati yoqilgan. Kalitni Binance’da o‘chirib, withdrawal ruxsatisiz yangisini yarating."
                        )
                    }
                    account
                }
                snapshot = result
                saved = true
                apiKey = ""
                secretKey = ""
                info = "Binance Spot TESTNET hisobiga xavfsiz ulanish muvaffaqiyatli."
            } catch (e: Exception) {
                snapshot = null
                saved = store.hasCredentials()
                error = e.message ?: "Binance bilan ulanish amalga oshmadi."
            } finally {
                busy = false
            }
        }
    }

    fun refresh() {
        busy = true
        error = null
        scope.launch {
            try {
                val result = withContext(Dispatchers.IO) { client.accountSnapshot() }
                if (result.canWithdraw) {
                    store.clear()
                    saved = false
                    snapshot = null
                    error = "Hisob API ruxsatlarida withdrawal yoqilgan. Kalitlar xavfsizlik uchun o‘chirildi."
                } else {
                    snapshot = result
                    info = "Balans yangilandi."
                }
            } catch (e: Exception) {
                error = e.message ?: "Hisob ma’lumotlarini olishda xato."
            } finally {
                busy = false
            }
        }
    }

    LazyColumn(
        Modifier.fillMaxSize().padding(16.dp),
        contentPadding = PaddingValues(bottom = 28.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        item {
            Column(verticalArrangement = Arrangement.spacedBy(5.dp)) {
                Text("BINANCE SPOT TESTNET", color = amber, fontSize = 24.sp, fontWeight = FontWeight.ExtraBold)
                Text("Telefonning o‘zidan Binance Spot TESTNET API ulanishi", color = muted, fontSize = 12.sp)
            }
        }
        item {
            Surface(color = card, shape = RoundedCornerShape(18.dp)) {
                Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Default.Link, null, tint = green)
                        Spacer(Modifier.width(8.dp))
                        Text(if (saved) "API kalitlari telefonda saqlangan" else "Binance API ulash", color = Color.White, fontWeight = FontWeight.Bold)
                    }
                    Text(
                        "API kalitlari Android Keystore bilan AES-GCM orqali shifrlanadi. Ular serverga yuborilmaydi.",
                        color = muted, fontSize = 11.sp
                    )
                    OutlinedTextField(
                        value = apiKey, onValueChange = { apiKey = it },
                        modifier = Modifier.fillMaxWidth(), singleLine = true,
                        label = { Text("Binance API Key") },
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedTextColor = Color.White, unfocusedTextColor = Color.White,
                            focusedLabelColor = amber, unfocusedLabelColor = muted
                        )
                    )
                    OutlinedTextField(
                        value = secretKey, onValueChange = { secretKey = it },
                        modifier = Modifier.fillMaxWidth(), singleLine = true,
                        label = { Text("Binance Secret Key") },
                        visualTransformation = PasswordVisualTransformation(),
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedTextColor = Color.White, unfocusedTextColor = Color.White,
                            focusedLabelColor = amber, unfocusedLabelColor = muted
                        )
                    )
                    Button(
                        onClick = { connect() }, enabled = !busy,
                        modifier = Modifier.fillMaxWidth().height(48.dp)
                    ) {
                        Text(if (busy) "ULANMOQDA..." else "SAQLASH VA BINANCE'GA ULASH")
                    }
                    if (saved) {
                        OutlinedButton(
                            onClick = { refresh() }, enabled = !busy,
                            modifier = Modifier.fillMaxWidth()
                        ) { Text("BALANSNI YANGILASH") }
                        OutlinedButton(
                            onClick = {
                                store.clear()
                                saved = false
                                snapshot = null
                                info = "API kalitlari telefondan o‘chirildi."
                                error = null
                            },
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            Icon(Icons.Default.DeleteOutline, null)
                            Spacer(Modifier.width(6.dp))
                            Text("API KALITLARINI O‘CHIRISH")
                        }
                    }
                }
            }
        }
        item {
            Surface(color = Color(0xFF2B2413), shape = RoundedCornerShape(16.dp)) {
                Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
                    Text("MUHIM XAVFSIZLIK TALABI", color = amber, fontWeight = FontWeight.Bold, fontSize = 12.sp)
                    Text(
                        "Binance API yaratishda Read va Spot Trading ruxsatlarini yoqing. Enable Withdrawals o‘chiq bo‘lsin. IP cheklovini yoqish tavsiya etiladi.",
                        color = Color.White, fontSize = 11.sp
                    )
                    Text("Bu TESTNET hisobidir: haqiqiy pul ishlatilmaydi. Mainnet LIVE rejimi xavfsizlik va sinovlardan keyin alohida ochiladi.", color = amber, fontSize = 11.sp)
                }
            }
        }
        error?.let { msg ->
            item {
                Surface(color = Color(0xFF321A22), shape = RoundedCornerShape(12.dp)) {
                    Text(msg, color = red, modifier = Modifier.padding(12.dp), fontSize = 12.sp)
                }
            }
        }
        info?.let { msg ->
            item {
                Surface(color = Color(0xFF102A24), shape = RoundedCornerShape(12.dp)) {
                    Text(msg, color = green, modifier = Modifier.padding(12.dp), fontSize = 12.sp)
                }
            }
        }
        snapshot?.let { account ->
            item {
                Surface(color = card, shape = RoundedCornerShape(18.dp)) {
                    Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text("SPOT HISOB HOLATI", color = amber, fontWeight = FontWeight.Bold)
                        Text("Savdo ruxsati: ${if (account.canTrade) "YOQILGAN" else "O‘CHIRILGAN"}", color = if (account.canTrade) green else red, fontSize = 12.sp)
                        Text("Pul yechish: O‘CHIRILGAN ✓", color = green, fontSize = 12.sp)
                        HorizontalDivider(color = Color(0xFF334155))
                        if (account.balances.isEmpty()) {
                            Text("Balanslar bo‘sh yoki nol.", color = muted, fontSize = 12.sp)
                        } else {
                            account.balances.take(30).forEach { balance ->
                                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                                    Text(balance.asset, color = Color.White, fontWeight = FontWeight.SemiBold)
                                    Text(
                                        String.format(Locale.US, "%.8f", balance.free) +
                                            if (balance.locked > 0.0) "  (+${String.format(Locale.US, "%.8f", balance.locked)} locked)" else "",
                                        color = Color.White, fontSize = 12.sp
                                    )
                                }
                            }
                        }
                    }
                }
            }
        }
        item {
            Text("Agar Binance HTTP 451 qaytarsa, bu tarmoq/hudud cheklovi bo‘lishi mumkin. Uni aylanib o‘tishga urinmaymiz; ruxsat etilgan tarmoqdan foydalanish kerak.", color = muted, fontSize = 10.sp)
        }
    }
}
