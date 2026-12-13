package com.goldenmind.ai

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class OpportunityRadarTest {
    @Test
    fun insufficientHistoryDoesNotCreateTradeSignal() {
        val tick = ScalpingTick("BTCUSDT", 100.0, 100.01, 100.0, 50.0, 1L, 1L)
        val signal = OpportunityRadar.evaluate(tick, listOf(100.0, 100.01, 100.02), 0.08)
        assertEquals(0, signal.score)
        assertFalse(signal.eligible)
    }

    @Test
    fun strongPositiveBookMomentumAndTightSpreadCanQualify() {
        val history = listOf(100.00, 100.02, 100.04, 100.06, 100.08, 100.10)
        val tick = ScalpingTick("BTCUSDT", 100.09, 100.10, 900.0, 100.0, 1L, 1L)
        val signal = OpportunityRadar.evaluate(tick, history, 0.08)
        assertTrue(signal.score in 0..100)
        assertTrue(signal.score >= 72)
        assertTrue(signal.eligible)
    }

    @Test
    fun wideSpreadReducesScoreAndCannotQualify() {
        val history = listOf(100.00, 100.02, 100.04, 100.06, 100.08, 100.10)
        val tick = ScalpingTick("BTCUSDT", 100.0, 100.3, 900.0, 100.0, 1L, 1L)
        val signal = OpportunityRadar.evaluate(tick, history, 0.08)
        assertFalse(signal.eligible)
    }
}
