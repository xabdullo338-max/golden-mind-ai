from pydantic import Field
from urllib.parse import urlparse
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    # Optional until PostgreSQL is provisioned; when set, startup fails closed if unreachable.
    database_url: str = ""
    trading_mode: str = "PAPER"
    # Explicit server-side feature flag. LIVE stays OFF unless deliberately enabled.
    live_trading_enabled: bool = False
    # Second explicit LIVE authorization gate. Both flags must be enabled before
    # the runner can place production orders.
    live_trading_authorized: bool = False
    # Independent hard ceilings for LIVE, tighter than normal risk settings.
    live_max_order_notional_usdt: float = Field(default=20.0, gt=0, le=1000)
    live_max_daily_loss_pct: float = Field(default=1.0, gt=0, le=5.0)

    initial_balance_usdt: float = Field(default=300.0, gt=0)
    max_risk_per_trade_pct: float = Field(default=0.25, gt=0, le=2.0)
    max_daily_loss_pct: float = Field(default=3.0, gt=0, le=10.0)
    max_open_positions: int = Field(default=3, ge=1, le=20)
    max_total_exposure_pct: float = Field(default=100.0, gt=0, le=1000)
    max_symbol_exposure_pct: float = Field(default=100.0, gt=0, le=1000)
    max_consecutive_losses: int = Field(default=0, ge=0, le=100)

    allowed_symbols: str = "BTCUSDT,ETHUSDT,BNBUSDT,SOLUSDT"

    scalping_enabled: bool = False
    scalping_target_trades_per_hour: int = Field(default=100, ge=1, le=1000)
    scalping_max_trades_per_hour: int = Field(default=100, ge=1, le=1000)
    scalping_cooldown_seconds: float = Field(default=0.5, ge=0, le=60)
    scalping_max_spread_pct: float = Field(default=0.08, gt=0, le=5)
    scalping_min_move_pct: float = Field(default=0.03, gt=0, le=10)
    max_market_data_age_seconds: float = Field(default=2.0, gt=0, le=60)
    risk_cooldown_seconds: float = Field(default=0.0, ge=0, le=60)

    # Safe runtime bootstrap. LIVE is never enabled by configuration alone.
    # Vercel/serverless instances must not run a perpetual trading loop. Set
    # RUN_TRADING_WORKER=true only on a dedicated always-on worker process.
    run_trading_worker: bool = False
    auto_register_accounts: bool = True
    binance_account_id: str = "BINANCE-01"
    binance_api_key: str = ""
    binance_api_secret: str = ""
    binance_base_url: str = "https://testnet.binance.vision"
    # Public read-only market data host; independent of TESTNET/LIVE execution.
    binance_market_data_url: str = "https://api.binance.com"
    market_intelligence_max_symbols: int = Field(default=30, ge=5, le=100)

    def validate_binance_runtime(self) -> None:
        if self.scalping_target_trades_per_hour > self.scalping_max_trades_per_hour:
            raise ValueError(
                "scalping_target_trades_per_hour cannot exceed scalping_max_trades_per_hour"
            )
        mode = self.trading_mode.upper()
        base = self.binance_base_url.rstrip("/").lower()
        if mode == "TESTNET" and "testnet.binance.vision" not in base:
            raise ValueError("TESTNET mode requires Binance Spot Testnet base URL")
        if mode == "LIVE" and "testnet.binance.vision" in base:
            raise ValueError("LIVE mode cannot use Binance Spot Testnet URL")
        if mode == "LIVE":
            parsed = urlparse(self.binance_base_url)
            allowed_hosts = {
                "api.binance.com",
                "api1.binance.com",
                "api2.binance.com",
                "api3.binance.com",
                "api4.binance.com",
            }
            if parsed.scheme != "https" or parsed.hostname not in allowed_hosts:
                raise ValueError(
                    "LIVE mode requires an official HTTPS Binance Spot API host"
                )
        if mode == "LIVE" and not self.live_trading_enabled:
            raise ValueError("LIVE mode requires live_trading_enabled=true")
        if mode == "LIVE" and not self.live_trading_authorized:
            raise ValueError("LIVE mode requires live_trading_authorized=true")
        if mode == "LIVE" and (
            not self.binance_api_key.strip() or not self.binance_api_secret.strip()
        ):
            raise ValueError("LIVE mode requires BINANCE_API_KEY and BINANCE_API_SECRET")

    @property
    def symbols(self) -> set[str]:
        return {s.strip().upper() for s in self.allowed_symbols.split(",") if s.strip()}
