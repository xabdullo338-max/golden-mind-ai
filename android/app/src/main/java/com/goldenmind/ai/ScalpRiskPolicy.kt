package com.goldenmind.ai

import java.time.Instant
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import kotlin.math.max

/**
 * Local PAPER-only risk controls. No broker or exchange order functionality.
 * The daily risk boundary is a UTC calendar day.
 */
internal class ScalpRiskPolicy(
    private val riskPerTrade: Double = 0.0025,
    private val dailyLossLimit: Double = 0.015,
    private val maxAggregateExposure: Double = 0.50,
    private val maxConsecutiveLosses: Int = 4,
    private val maxOpenPositions: Int = 5
) {
    private var utcDay: String? = null
    private var dayStartEquity: Double = 0.0
    private var dailyLossLocked = false
    private var consecutiveLosses = 0

    init {
        require(riskPerTrade in 0.0..1.0)
        require(dailyLossLimit in 0.0..1.0)
        require(maxAggregateExposure in 0.0..1.0)
        require(maxConsecutiveLosses > 0 && maxOpenPositions > 0)
    }

    fun refreshDay(nowMs: Long, equity: Double) {
        val day = DateTimeFormatter.ISO_LOCAL_DATE.format(
            Instant.ofEpochMilli(nowMs).atZone(ZoneOffset.UTC).toLocalDate()
        )
        if (utcDay != day) {
            utcDay = day
            dayStartEquity = max(0.0, equity)
            dailyLossLocked = false
        }
        if (dayStartEquity > 0.0 && equity <= dayStartEquity * (1.0 - dailyLossLimit)) {
            dailyLossLocked = true
        }
    }

    fun entryBlockReason(
        equity: Double,
        openExposure: Double,
        openPositions: Int,
        symbolAlreadyOpen: Boolean
    ): String? = when {
        dailyLossLocked -> "Kunlik zarar limiti 1.5%: yangi pozitsiyalar bloklandi"
        consecutiveLosses >= maxConsecutiveLosses -> "Ketma-ket 4 ta zarar: pauza"
        symbolAlreadyOpen -> "Bu juftlikda pozitsiya allaqachon ochiq"
        openPositions >= maxOpenPositions -> "Maksimal 5 ta ochiq pozitsiya"
        equity <= 0.0 -> "Equity musbat emas"
        openExposure >= equity * maxAggregateExposure -> "Umumiy ekspozitsiya 50% limitga yetdi"
        else -> null
    }

    fun allowedNotional(
        equity: Double,
        openExposure: Double,
        availableBalance: Double,
        maxPositionNotional: Double,
        stopDistancePct: Double,
        feeRate: Double,
        slippageRate: Double
    ): Double {
        if (equity <= 0.0 || stopDistancePct <= 0.0) return 0.0
        // Conservative round-trip estimate: stop movement + two fees + two slippage legs.
        val estimatedLossFraction = stopDistancePct + (2.0 * feeRate) + (2.0 * slippageRate)
        if (estimatedLossFraction <= 0.0) return 0.0
        val riskBudget = equity * riskPerTrade
        val riskSizedNotional = riskBudget / estimatedLossFraction
        val remainingExposure = max(0.0, equity * maxAggregateExposure - openExposure)
        return minOf(
            riskSizedNotional,
            maxPositionNotional,
            remainingExposure,
            availableBalance
        ).coerceAtLeast(0.0)
    }

    fun onClosedTrade(netPnl: Double) {
        when {
            netPnl < 0.0 -> consecutiveLosses += 1
            netPnl > 0.0 -> consecutiveLosses = 0
        }
    }

    fun consecutiveLossCount(): Int = consecutiveLosses
    fun isDailyLossLocked(): Boolean = dailyLossLocked
    fun dailyStartEquity(): Double = dayStartEquity
}
