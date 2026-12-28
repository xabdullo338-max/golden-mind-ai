package com.goldenmind.ai

import java.time.Instant
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import kotlin.math.max

/** Local PAPER-only risk controls. Daily risk boundary is a UTC calendar day. */
internal class ScalpRiskPolicy(
    private val riskPerTrade: Double = 0.0025,
    private val dailyLossLimit: Double = 0.015,
    private val maxAggregateExposure: Double = 0.50,
    private val maxConsecutiveLosses: Int = 4,
    private val maxOpenPositions: Int = 15,
    private val lossCooldownMs: Long = 90_000L
) {
    private var utcDay: String? = null
    private var dayStartEquity: Double = 0.0
    private var dailyLossLocked = false
    private var consecutiveLosses = 0
    private var cooldownUntilMs = 0L

    init {
        require(riskPerTrade in 0.0..1.0)
        require(dailyLossLimit in 0.0..1.0)
        require(maxAggregateExposure in 0.0..1.0)
        require(maxConsecutiveLosses > 0 && maxOpenPositions > 0)
        require(lossCooldownMs >= 0L)
    }

    fun refreshDay(nowMs: Long, equity: Double) {
        val day = DateTimeFormatter.ISO_LOCAL_DATE.format(
            Instant.ofEpochMilli(nowMs).atZone(ZoneOffset.UTC).toLocalDate()
        )
        if (utcDay != day) {
            utcDay = day
            dayStartEquity = max(0.0, equity)
            dailyLossLocked = false
            consecutiveLosses = 0
            cooldownUntilMs = 0L
        }
        if (dayStartEquity > 0.0 && equity <= dayStartEquity * (1.0 - dailyLossLimit)) {
            dailyLossLocked = true
        }
    }

    fun entryBlockReason(
        equity: Double,
        openExposure: Double,
        openPositions: Int,
        symbolAlreadyOpen: Boolean,
        nowMs: Long = System.currentTimeMillis()
    ): String? {
        if (consecutiveLosses >= maxConsecutiveLosses && nowMs >= cooldownUntilMs) {
            consecutiveLosses = 0
            cooldownUntilMs = 0L
        }
        return when {
            dailyLossLocked -> "Kunlik zarar limiti 1.5%: yangi pozitsiyalar bloklandi"
            nowMs < cooldownUntilMs -> "Ketma-ket zararlar: vaqtinchalik pauza ${((cooldownUntilMs - nowMs) / 1000L).coerceAtLeast(1L)}s"
            symbolAlreadyOpen -> "Bu juftlikda pozitsiya allaqachon ochiq"
            openPositions >= maxOpenPositions -> "Maksimal 15 ta ochiq pozitsiya"
            equity <= 0.0 -> "Equity musbat emas"
            openExposure >= equity * maxAggregateExposure -> "Umumiy ekspozitsiya 50% limitga yetdi"
            else -> null
        }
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
        val estimatedLossFraction = stopDistancePct + (2.0 * feeRate) + (2.0 * slippageRate)
        if (estimatedLossFraction <= 0.0) return 0.0
        val riskBudget = equity * riskPerTrade
        val riskSizedNotional = riskBudget / estimatedLossFraction
        val remainingExposure = max(0.0, equity * maxAggregateExposure - openExposure)
        return minOf(riskSizedNotional, maxPositionNotional, remainingExposure, availableBalance).coerceAtLeast(0.0)
    }

    fun onClosedTrade(netPnl: Double, nowMs: Long = System.currentTimeMillis()) {
        when {
            netPnl < 0.0 -> {
                consecutiveLosses += 1
                if (consecutiveLosses >= maxConsecutiveLosses) {
                    cooldownUntilMs = max(cooldownUntilMs, nowMs + lossCooldownMs)
                }
            }
            netPnl > 0.0 -> {
                consecutiveLosses = 0
                cooldownUntilMs = 0L
            }
        }
    }

    fun cooldownRemainingMs(nowMs: Long): Long = (cooldownUntilMs - nowMs).coerceAtLeast(0L)
    fun consecutiveLossCount(): Int = consecutiveLosses
    fun isDailyLossLocked(): Boolean = dailyLossLocked
    fun dailyStartEquity(): Double = dayStartEquity
}
