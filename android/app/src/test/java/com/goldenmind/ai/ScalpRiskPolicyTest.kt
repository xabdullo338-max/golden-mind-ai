package com.goldenmind.ai

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.Instant

class ScalpRiskPolicyTest {
    private fun utcMillis(value: String) = Instant.parse(value).toEpochMilli()

    @Test
    fun dailyLossLimitLocksNewEntriesAtOnePointFivePercent() {
        val policy = ScalpRiskPolicy()
        val now = utcMillis("2026-12-12T10:00:00Z")
        policy.refreshDay(now, 300.0)
        assertNull(policy.entryBlockReason(300.0, 0.0, 0, false))

        policy.refreshDay(now + 1_000, 295.5)
        assertNotNull(policy.entryBlockReason(295.5, 0.0, 0, false))
        assertTrue(policy.isDailyLossLocked())
    }

    @Test
    fun dailyLossLockResetsAtNextUtcDay() {
        val policy = ScalpRiskPolicy()
        val dayOne = utcMillis("2026-12-12T23:59:00Z")
        policy.refreshDay(dayOne, 300.0)
        policy.refreshDay(dayOne + 1_000, 295.0)
        assertTrue(policy.isDailyLossLocked())

        policy.refreshDay(utcMillis("2026-12-13T00:00:00Z"), 295.0)
        assertTrue(!policy.isDailyLossLocked())
        assertNull(policy.entryBlockReason(295.0, 0.0, 0, false))
    }

    @Test
    fun fourConsecutiveLossesPauseForNinetySecondsThenRecover() {
        val policy = ScalpRiskPolicy()
        val now = utcMillis("2026-12-12T10:00:00Z")
        repeat(4) { policy.onClosedTrade(-0.10, now + it) }
        assertEquals(4, policy.consecutiveLossCount())
        assertNotNull(policy.entryBlockReason(300.0, 0.0, 0, false, now + 10))
        assertNull(policy.entryBlockReason(300.0, 0.0, 0, false, now + 90_010))
        assertEquals(0, policy.consecutiveLossCount())
    }

    @Test
    fun notionalRespectsTenDollarPositionCapAndFiftyPercentPortfolioCap() {
        val policy = ScalpRiskPolicy()
        val notional = policy.allowedNotional(
            equity = 300.0,
            openExposure = 145.0,
            availableBalance = 100.0,
            maxPositionNotional = 10.0,
            stopDistancePct = 0.003,
            feeRate = 0.001,
            slippageRate = 0.0005
        )
        assertTrue(notional in 0.0..5.0)
    }

    @Test
    fun maxFifteenPositionsAndDuplicateSymbolAreBlocked() {
        val policy = ScalpRiskPolicy()
        assertNotNull(policy.entryBlockReason(300.0, 0.0, 15, false))
        assertNotNull(policy.entryBlockReason(300.0, 0.0, 1, true))
    }
}
