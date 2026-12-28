package com.goldenmind.ai

import kotlin.math.abs

/** Explainable PAPER-only scorer using bookTicker and short mid-price history. */
internal data class OpportunitySignal(
    val score: Int, val strategy: String, val momentumPct: Double,
    val bidShare: Double, val spreadPct: Double, val volatilityPct: Double,
    val reasons: List<String>
) { val eligible: Boolean get() = score >= 72 }

internal object OpportunityRadar {
    fun evaluate(tick: ScalpingTick, history: List<Double>, maxSpreadPct: Double): OpportunitySignal {
        if (history.size < 6 || history.any { !it.isFinite() || it <= 0.0 }) {
            return OpportunitySignal(0, "DATA_WARMUP", 0.0, 0.5, tick.spreadPct, 0.0, listOf("Narx tarixi yetarli emas"))
        }
        val changes = history.zipWithNext { a, b -> (b - a) / a * 100.0 }
        val momentum = (history.last() - history.first()) / history.first() * 100.0
        val mean = history.average()
        val deviation = history.map { abs(it - mean) / mean * 100.0 }.average()
        val totalQty = tick.bidQuantity + tick.askQuantity
        val bidShare = if (totalQty > 0.0) tick.bidQuantity / totalQty else 0.5
        val positiveRatio = changes.count { it > 0.0 }.toDouble() / changes.size
        val spreadScore = when {
            tick.spreadPct <= maxSpreadPct * 0.25 -> 15
            tick.spreadPct <= maxSpreadPct * 0.50 -> 12
            tick.spreadPct <= maxSpreadPct -> 8
            else -> 0
        }
        val trendScore = when {
            momentum >= 0.025 && positiveRatio >= 0.70 -> 20
            momentum >= 0.012 && positiveRatio >= 0.60 -> 15
            momentum > 0.0 && positiveRatio >= 0.50 -> 9
            else -> 0
        }
        val flowScore = when {
            bidShare >= 0.64 -> 20
            bidShare >= 0.58 -> 16
            bidShare >= 0.54 -> 11
            bidShare >= 0.51 -> 6
            else -> 0
        }
        val momentumScore = when {
            momentum in 0.015..0.20 -> 15
            momentum in 0.005..0.30 -> 10
            momentum > 0.0 -> 5
            else -> 0
        }
        val volatilityScore = when {
            deviation in 0.005..0.08 -> 10
            deviation in 0.001..0.15 -> 7
            deviation < 0.20 -> 3
            else -> 0
        }
        val extensionPct = (tick.mid - mean) / mean * 100.0
        val extensionScore = if (extensionPct in -0.02..0.08) 10 else 3
        val liquidityScore = if (totalQty > 0.0 && tick.bid > 0.0 && tick.ask >= tick.bid) 10 else 0
        val rawScore = (spreadScore + trendScore + flowScore + momentumScore +
            volatilityScore + extensionScore + liquidityScore).coerceIn(0, 100)
        // A wide spread is a hard execution veto, not merely a scoring penalty.
        val score = if (tick.spreadPct > maxSpreadPct) minOf(rawScore, 71) else rawScore
        val strategy = when {
            trendScore >= 15 && momentumScore >= 10 -> "TREND_MOMENTUM"
            flowScore >= 16 && momentum > 0.0 -> "ORDERBOOK_IMBALANCE"
            extensionPct < -0.02 && momentum > 0.0 -> "PULLBACK_RECOVERY"
            else -> "MULTI_FACTOR"
        }
        val reasons = listOf(
            "Trend ${trendScore}/20",
            "Flow ${flowScore}/20",
            "Spread ${"%.4f".format(java.util.Locale.US, tick.spreadPct)}%",
            "Volatility ${"%.4f".format(java.util.Locale.US, deviation)}%"
        )
        return OpportunitySignal(score, strategy, momentum, bidShare, tick.spreadPct, deviation, reasons)
    }
}
