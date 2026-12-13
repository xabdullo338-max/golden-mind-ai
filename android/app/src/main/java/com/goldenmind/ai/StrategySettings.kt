package com.goldenmind.ai

import android.content.Context

object StrategySettings {
    const val SCALP_MOMENTUM = "scalp_momentum_orderbook"
    const val PAPER_EMA = "paper_ema_crossover"
    const val AI_INTELLIGENCE = "ai_market_intelligence"
    private const val PREFS = "gmai_strategy_settings"
    fun isEnabled(context: Context, id: String): Boolean =
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean(id, true)
    fun setEnabled(context: Context, id: String, enabled: Boolean) {
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean(id, enabled).apply()
    }
}
