package com.goldenmind.ai

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class PaperAccountingGuardTest {
    @Test fun noOpenPositionsReconcileAgainstRealizedPnl() {
        val result = PaperAccountingGuard.check(300.0, 299.667, -0.333, 0.0)
        assertTrue(result.isBalanced)
        assertEquals(0.0, result.driftUsdt, 0.000001)
    }

    @Test fun reservedEntryCostIsIncludedForOpenPositions() {
        assertTrue(PaperAccountingGuard.check(300.0, 290.0, 0.0, 10.0).isBalanced)
    }

    @Test fun unexplainedCashShortfallIsDetected() {
        val result = PaperAccountingGuard.check(300.0, 279.67, -0.333, 0.0)
        assertFalse(result.isBalanced)
        assertEquals(-19.997, result.driftUsdt, 0.000001)
    }

    @Test(expected = IllegalArgumentException::class)
    fun nonFiniteInputsAreRejected() {
        PaperAccountingGuard.check(300.0, Double.NaN, 0.0, 0.0)
    }
}
