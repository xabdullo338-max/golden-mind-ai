package com.goldenmind.ai

import kotlin.math.abs
import kotlin.math.sqrt

data class CandlePoint(
    val openTime: Long,
    val open: Double,
    val high: Double,
    val low: Double,
    val close: Double,
    val volume: Double
)

data class IndicatorSnapshot(
    val symbol: String,
    val lastPrice: Double,
    val ema9: Double,
    val ema21: Double,
    val ema50: Double,
    val rsi14: Double,
    val macd: Double,
    val macdSignal: Double,
    val macdHistogram: Double,
    val bollingerUpper: Double,
    val bollingerMiddle: Double,
    val bollingerLower: Double,
    val atr14Pct: Double,
    val volumeRatio: Double,
    val trend: String,
    val signal: String,
    val confidence: Int,
    val reasons: List<String>,
    val candleTime: Long
)


data class BacktestSummary(
    val trades: Int,
    val wins: Int,
    val losses: Int,
    val netPnlPct: Double,
    val maxDrawdownPct: Double,
    val winRatePct: Double,
    val profitFactor: Double
)

object MarketIntelligence {
    private fun ema(values: List<Double>, period: Int): List<Double> {
        require(values.size >= period)
        val alpha = 2.0 / (period + 1.0)
        var current = values.take(period).average()
        val out = MutableList(values.size) { current }
        out[period - 1] = current
        for (i in period until values.size) {
            current = alpha * values[i] + (1.0 - alpha) * current
            out[i] = current
        }
        return out
    }

    private fun rsi(values: List<Double>, period: Int = 14): Double {
        var gains = 0.0
        var losses = 0.0
        for (i in values.size - period until values.size) {
            val change = values[i] - values[i - 1]
            if (change > 0) gains += change else losses -= change
        }
        val avgGain = gains / period
        val avgLoss = losses / period
        if (avgLoss == 0.0) return if (avgGain == 0.0) 50.0 else 100.0
        val rs = avgGain / avgLoss
        return 100.0 - (100.0 / (1.0 + rs))
    }

    fun analyze(symbol: String, candles: List<CandlePoint>): IndicatorSnapshot {
        require(candles.size >= 60) { "Tahlil uchun kamida 60 ta yopilgan sham kerak." }
        val closes = candles.map { it.close }
        val ema9 = ema(closes, 9).last()
        val ema21 = ema(closes, 21).last()
        val ema50 = ema(closes, 50).last()
        val ema12Series = ema(closes, 12)
        val ema26Series = ema(closes, 26)
        val macdSeries = closes.indices.map { ema12Series[it] - ema26Series[it] }
        val signalSeries = ema(macdSeries, 9)
        val macd = macdSeries.last()
        val macdSignal = signalSeries.last()
        val rsi14 = rsi(closes)
        val recent = closes.takeLast(20)
        val middle = recent.average()
        val variance = recent.sumOf { (it - middle) * (it - middle) } / recent.size
        val deviation = sqrt(variance)
        val tr = candles.indices.map { i ->
            val c = candles[i]
            if (i == 0) c.high - c.low else maxOf(
                c.high - c.low,
                abs(c.high - candles[i - 1].close),
                abs(c.low - candles[i - 1].close)
            )
        }
        val atr = tr.takeLast(14).average()
        val avgVolume = candles.dropLast(1).takeLast(20).map { it.volume }.average().coerceAtLeast(1e-12)
        val volumeRatio = candles.last().volume / avgVolume
        val reasons = mutableListOf<String>()
        var bullish = 0
        var bearish = 0
        if (ema9 > ema21) { bullish++; reasons += "EMA 9 EMA 21 dan yuqori" }
        else { bearish++; reasons += "EMA 9 EMA 21 dan past" }
        if (ema21 > ema50) { bullish++; reasons += "O‘rta trend yuqoriga" }
        else { bearish++; reasons += "O‘rta trend pastga" }
        if (macd > macdSignal) { bullish++; reasons += "MACD signal chizig‘idan yuqori" }
        else { bearish++; reasons += "MACD signal chizig‘idan past" }
        if (rsi14 in 50.0..68.0) { bullish++; reasons += "RSI ijobiy zonada" }
        else if (rsi14 < 45.0) { bearish++; reasons += "RSI zaif zonada" }
        else if (rsi14 > 72.0) reasons += "RSI haddan tashqari yuqori — ehtiyot"
        if (volumeRatio >= 1.25) reasons += "Hajm o‘rtachadan yuqori"
        val score = bullish - bearish
        val confidence = (50 + score * 10 + if (volumeRatio >= 1.25) 5 else 0).coerceIn(0, 90)
        val signal = when {
            bullish >= 4 && rsi14 < 70.0 && volumeRatio >= 0.8 -> "BUY CANDIDATE"
            bearish >= 4 -> "SELL / AVOID"
            else -> "WAIT"
        }
        val trend = when {
            ema9 > ema21 && ema21 > ema50 -> "STRONG UPTREND"
            ema9 < ema21 && ema21 < ema50 -> "STRONG DOWNTREND"
            ema9 > ema21 -> "SHORT-TERM BULLISH"
            ema9 < ema21 -> "SHORT-TERM BEARISH"
            else -> "SIDEWAYS"
        }
        return IndicatorSnapshot(
            symbol, closes.last(), ema9, ema21, ema50, rsi14,
            macd, macdSignal, macd - macdSignal,
            middle + 2 * deviation, middle, middle - 2 * deviation,
            if (closes.last() > 0) atr / closes.last() * 100.0 else 0.0,
            volumeRatio, trend, signal, confidence, reasons, candles.last().openTime
        )
    }
}

    /**
     * Educational historical simulation: EMA 9/21 crossover, RSI confirmation,
     * fixed 0.10% fee per side and 0.05% modeled slippage per side.
     * It is not a promise of future performance and excludes live execution effects.
     */
    fun backtest(candles: List<CandlePoint>, initialQuote: Double = 1000.0): BacktestSummary {
        require(candles.size >= 60)
        require(initialQuote > 0.0 && initialQuote.isFinite())
        val closes = candles.map { it.close }
        val fast = ema(closes, 9)
        val slow = ema(closes, 21)
        var cash = initialQuote
        var quantity = 0.0
        var entryCost = 0.0
        var trades = 0
        var wins = 0
        var losses = 0
        var grossProfit = 0.0
        var grossLoss = 0.0
        var peak = initialQuote
        var maxDrawdown = 0.0
        var lastEquity = initialQuote
        for (i in 50 until candles.lastIndex) {
            val window = closes.subList(0, i + 1)
            val rsiValue = rsi(window)
            val crossUp = fast[i - 1] <= slow[i - 1] && fast[i] > slow[i] && rsiValue in 50.0..68.0
            val crossDown = fast[i - 1] >= slow[i - 1] && fast[i] < slow[i]
            val price = candles[i].close
            if (quantity == 0.0 && crossUp) {
                val spend = minOf(cash, initialQuote * 0.10)
                if (spend >= 5.0) {
                    quantity = (spend * (1.0 - 0.001)) / (price * (1.0 + 0.0005))
                    entryCost = spend
                    cash -= spend
                }
            } else if (quantity > 0.0 && crossDown) {
                val proceeds = quantity * price * (1.0 - 0.001) * (1.0 - 0.0005)
                val pnl = proceeds - entryCost
                cash += proceeds
                trades++
                if (pnl > 0) { wins++; grossProfit += pnl } else { losses++; grossLoss += -pnl }
                quantity = 0.0
                entryCost = 0.0
            }
            val equity = cash + quantity * price
            peak = maxOf(peak, equity)
            if (peak > 0.0) maxDrawdown = maxOf(maxDrawdown, (peak - equity) / peak * 100.0)
            lastEquity = equity
        }
        if (quantity > 0.0) {
            val lastPrice = candles.last().close
            val proceeds = quantity * lastPrice * (1.0 - 0.001) * (1.0 - 0.0005)
            val pnl = proceeds - entryCost
            cash += proceeds
            trades++
            if (pnl > 0) { wins++; grossProfit += pnl } else { losses++; grossLoss += -pnl }
            lastEquity = cash
        }
        val netPnlPct = (lastEquity - initialQuote) / initialQuote * 100.0
        return BacktestSummary(
            trades, wins, losses, netPnlPct, maxDrawdown,
            if (trades > 0) wins.toDouble() / trades * 100.0 else 0.0,
            if (grossLoss > 0.0) grossProfit / grossLoss else if (grossProfit > 0.0) Double.POSITIVE_INFINITY else 0.0
        )
    }
}
