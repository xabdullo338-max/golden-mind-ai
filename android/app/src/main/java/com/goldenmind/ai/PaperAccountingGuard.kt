package com.goldenmind.ai

import kotlin.math.abs

internal data class PaperAccountingResult(
    val expectedEquityUsdt: Double,
    val actualEquityUsdt: Double,
    val driftUsdt: Double,
    val isBalanced: Boolean
)

/** Reconciles cash plus reserved entry costs against initial capital plus realized PnL. */
internal object PaperAccountingGuard {
    const val DEFAULT_TOLERANCE_USDT = 0.0001

    fun check(
        initialBalanceUsdt: Double,
        cashBalanceUsdt: Double,
        realizedPnlUsdt: Double,
        openEntryCostsUsdt: Double,
        toleranceUsdt: Double = DEFAULT_TOLERANCE_USDT
    ): PaperAccountingResult {
        val values = listOf(initialBalanceUsdt, cashBalanceUsdt, realizedPnlUsdt, openEntryCostsUsdt, toleranceUsdt)
        require(values.all { it.isFinite() }) { "Accounting inputs must be finite." }
        require(initialBalanceUsdt >= 0.0 && cashBalanceUsdt >= 0.0 && openEntryCostsUsdt >= 0.0 && toleranceUsdt >= 0.0)
        val expected = initialBalanceUsdt + realizedPnlUsdt
        val actual = cashBalanceUsdt + openEntryCostsUsdt
        val drift = actual - expected
        return PaperAccountingResult(expected, actual, drift, abs(drift) <= toleranceUsdt)
    }
}
