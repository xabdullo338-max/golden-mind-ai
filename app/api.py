from __future__ import annotations

import asyncio
import os
import sqlite3
import psycopg

from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, Field

from .account_manager import AccountManager
from .broker_accounts import BrokerAccountStore
from .tenant_runtime import TenantRiskConfig, TenantRuntimeRegistry
from .auth import authenticate, create_access_token, current_user, require_scope, role_scopes
from .config import Settings
from .daily_risk_state import DailyRiskStateStore
from .event_bus import EventBus
from .execution_gate import ExecutionGate
from .journal import TradingJournal
from .kill_switch import KillSwitch, EmergencySafetySystem
from .market_data_store import MarketDataStore
from .order_router import OrderRouter
from .portfolio_state import PortfolioStateManager
from .risk_engine import RiskEngine
from .risk_snapshot import RiskSnapshotProvider
from .position_engine import PositionEngine
from .pending_orders import PendingOrderStore
from .account_freezes import AccountFreezeStore
from .circuit_breaker import CircuitBreaker
from .runtime import build_binance_runtime, start_binance_runtime, stop_binance_runtime
from .live_strategy import LiveStrategyRunner
from .strategy_engine import AdaptiveEnsembleStrategy, Candle
from .storage import data_path, validate_worker_storage
from .market_intelligence import MarketIntelligenceService
from .users import DuplicateRecordError, get_user_store

settings = Settings()
accounts = AccountManager()
kill_switch = KillSwitch()
execution_gate = ExecutionGate(
    live_trading_enabled=settings.live_trading_enabled,
    live_trading_authorized=settings.live_trading_authorized,
)
portfolio_state = PortfolioStateManager()
positions = PositionEngine()
market_data = MarketDataStore()
pending_orders = PendingOrderStore()
account_freezes = AccountFreezeStore()
event_bus = EventBus()
emergency = EmergencySafetySystem(accounts, kill_switch, event_bus, account_freezes=account_freezes)
journal = TradingJournal(data_path("golden_mind_ai.db"))

risk_engine = RiskEngine(
    max_risk_per_trade_pct=settings.max_risk_per_trade_pct,
    max_daily_loss_pct=min(settings.max_daily_loss_pct, settings.live_max_daily_loss_pct)
    if settings.live_trading_enabled else settings.max_daily_loss_pct,
    max_open_positions=settings.max_open_positions,
    max_total_exposure_pct=settings.max_total_exposure_pct,
    max_symbol_exposure_pct=settings.max_symbol_exposure_pct,
    max_market_data_age_seconds=settings.max_market_data_age_seconds,
    max_order_notional_usdt=settings.live_max_order_notional_usdt if settings.live_trading_enabled else None,
    max_spread_pct=settings.scalping_max_spread_pct,
    cooldown_seconds=settings.risk_cooldown_seconds,
    max_consecutive_losses=settings.max_consecutive_losses,
)

execution_circuit = CircuitBreaker(failure_threshold=3, reset_after_seconds=60.0)

risk_snapshot_provider = RiskSnapshotProvider(
    daily_risk_store=DailyRiskStateStore(data_path("golden_mind_risk.db")),
    positions=positions,
)


async def _market_tick(account_id: str, symbol: str):
    managed = accounts.accounts.get(account_id)
    if managed is None:
        return None
    return await managed.adapter.get_market_tick(symbol)


order_router = OrderRouter(
    accounts,
    kill_switch=kill_switch,
    execution_gate=execution_gate,
    portfolio_state=portfolio_state,
    risk_engine=risk_engine,
    risk_snapshot_provider=risk_snapshot_provider,
    market_tick_provider=_market_tick,
    market_data_store=market_data,
    emergency=emergency,
    pending_orders=pending_orders,
    circuit_breaker=execution_circuit,
    account_freezes=account_freezes,
)

tenant_runtime_registry = TenantRuntimeRegistry()
runtime = None
strategy_task = None
reconciliation_task = None
strategy_engine = AdaptiveEnsembleStrategy()
strategy_runner: LiveStrategyRunner | None = None


async def _reconciliation_loop() -> None:
    while True:
        try:
            if runtime is not None:
                result = await runtime.recovery.recover_account(runtime.account_id)
                if not result.confirmed:
                    # Recovery itself freezes the account when broker truth
                    # cannot be established; keep retrying without submitting
                    # new orders.
                    pass
        except Exception:
            import logging
            logging.getLogger(__name__).exception("periodic reconciliation failed")
        await asyncio.sleep(30)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global runtime, strategy_task, reconciliation_task, strategy_runner
    # A perpetual worker must never rely on serverless /tmp or an implicit local path.
    validate_worker_storage(settings.run_trading_worker)
    if settings.trading_mode.upper() in {"PAPER", "TESTNET", "LIVE"}:
        runtime = build_binance_runtime(
            settings, accounts, portfolio_state, event_bus, journal,
            positions=positions, market_data=market_data,
            emergency=emergency, pending_orders=pending_orders,
        )
        # The runtime owns the authoritative lifecycle/coordinator. Wire the
        # router to it so restart duplicate protection and submission history
        # use the same state as websocket execution and recovery.
        order_router.lifecycle = runtime.coordinator.lifecycle
        order_router.execution_coordinator = runtime.coordinator
        await start_binance_runtime(runtime)
        if settings.run_trading_worker:
            reconciliation_task = asyncio.create_task(_reconciliation_loop())
            if runtime.adapter.account.mode in {"TESTNET", "LIVE"}:
                strategy_runner = LiveStrategyRunner(
                    settings=settings,
                    accounts=accounts,
                    router=order_router,
                    portfolio_state=portfolio_state,
                    risk_engine=risk_engine,
                    market_data=market_data,
                    strategy=AdaptiveEnsembleStrategy(),
                )
                strategy_task = asyncio.create_task(strategy_runner.run_forever())
    yield
    if strategy_runner is not None:
        strategy_runner.enabled = False
    if strategy_task is not None:
        strategy_task.cancel()
        try:
            await strategy_task
        except asyncio.CancelledError:
            pass
    if reconciliation_task is not None:
        reconciliation_task.cancel()
        try:
            await reconciliation_task
        except asyncio.CancelledError:
            pass
    if runtime is not None:
        await stop_binance_runtime(runtime)


app = FastAPI(title="Golden Mind AI", version="1.0.0", lifespan=lifespan)

@app.get("/terminal", include_in_schema=False)
async def desktop_terminal():
    """Serve the local desktop terminal; data endpoints remain bearer-authenticated."""
    from pathlib import Path

    terminal_file = Path(__file__).resolve().parents[1] / "desktop" / "terminal.html"
    if not terminal_file.is_file():
        raise HTTPException(status_code=404, detail="Desktop terminal UI is not installed")
    return FileResponse(terminal_file, media_type="text/html")


@app.get("/admin", include_in_schema=False)
async def super_admin_console():
    """Serve the Super Admin UI; all data and mutations remain API-authorized."""
    from pathlib import Path

    admin_file = Path(__file__).resolve().parents[1] / "desktop" / "admin.html"
    if not admin_file.is_file():
        raise HTTPException(status_code=404, detail="Super Admin console is not installed")
    return FileResponse(admin_file, media_type="text/html")


class TenantCreateIn(BaseModel):
    tenant_id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=120)


class UserCreateIn(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=12, max_length=256)
    role: str = Field(default="viewer", pattern="^(tenant_admin|trader|viewer)$")
    tenant_id: str = Field(min_length=1, max_length=100)


class PasswordResetIn(BaseModel):
    password: str = Field(min_length=12, max_length=256)


class BrokerAccountCreateIn(BaseModel):
    broker: str = Field(pattern="^(BINANCE|binance|IBKR|ibkr)$")
    api_key: str = Field(min_length=1, max_length=4096)
    api_secret: str | None = Field(default=None, max_length=4096)
    mode: str = Field(default="PAPER", pattern="^(PAPER|paper|TESTNET|testnet|DEMO|demo)$")


class BrokerRiskProfileIn(BaseModel):
    risk_per_trade_pct: float = Field(gt=0, le=0.25)
    max_position_pct: float = Field(gt=0, le=25.0)
    daily_loss_limit_pct: float = Field(gt=0, le=1.5)
    max_total_exposure_pct: float = Field(gt=0, le=50.0)
    max_open_positions: int = Field(ge=1, le=3)
    max_consecutive_losses: int = Field(ge=1, le=4)
    max_trades_per_hour: int = Field(ge=1, le=100)

    class Config:
        extra = "forbid"


class OrderIn(BaseModel):
    client_order_id: str = Field(min_length=1)
    symbol: str = Field(min_length=1)
    side: str
    quantity: float = Field(gt=0)
    order_type: str = "MARKET"
    limit_price: float | None = Field(default=None, gt=0)
    metadata: dict = Field(default_factory=dict)


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "golden-mind-ai",
        "trading_mode": settings.trading_mode.upper(),
        "live_enabled": execution_gate.live_trading_enabled,
        "live_authorized": execution_gate.live_trading_authorized,
        "accounts": len(accounts.accounts),
        "bot_worker_enabled": settings.run_trading_worker,
        "scalping_enabled": settings.scalping_enabled,
        "bot_enabled": bool(strategy_runner and strategy_runner.enabled),
        "bot_runner_active": bool(strategy_task is not None and not strategy_task.done()),
        "account_confirmed": bool(
            portfolio_state.get(settings.binance_account_id)
            and portfolio_state.get(settings.binance_account_id).confirmed
        ),
        "kill_switch": kill_switch.global_enabled,
        "execution_circuit": execution_circuit.snapshot(),
    }


@app.post("/token")
async def token(form_data: OAuth2PasswordRequestForm = Depends()):
    try:
        user = authenticate(form_data.username, form_data.password)
    except (OSError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail="Authentication storage is unavailable") from exc
    if user is None:
        raise HTTPException(status_code=401, detail="Incorrect username or password")
    scopes = role_scopes(user["role"])
    return {
        "access_token": create_access_token(
            user["username"],
            scopes,
            role=user["role"],
            tenant_id=user.get("tenant_id"),
            token_version=user.get("token_version", 0),
        ),
        "token_type": "bearer",
    }


@app.get("/protected/ping")
async def protected_ping(_: dict = Depends(require_scope("read"))):
    return {"status": "ok"}

def _persistent_user_store():
    # Serverless /tmp storage is ephemeral. Hosted user administration must
    # use PostgreSQL through DATABASE_URL.
    if os.getenv("VERCEL") == "1" and not os.getenv("DATABASE_URL", "").strip():
        raise HTTPException(
            status_code=503,
            detail="User administration requires PostgreSQL; configure DATABASE_URL in the hosting environment",
        )
    try:
        return get_user_store()
    except (OSError, RuntimeError, ValueError, sqlite3.Error, psycopg.Error) as exc:
        raise HTTPException(status_code=503, detail="User database is unavailable") from exc


@app.get("/admin/tenants")
async def admin_list_tenants(_: dict = Depends(require_scope("super_admin"))):
    return {"tenants": _persistent_user_store().list_tenants()}


@app.post("/admin/tenants", status_code=201)
async def admin_create_tenant(
    payload: TenantCreateIn,
    actor: dict = Depends(require_scope("super_admin")),
):
    try:
        _persistent_user_store().create_tenant(
            payload.tenant_id,
            payload.name,
            actor=actor["sub"],
        )
    except DuplicateRecordError as exc:
        raise HTTPException(status_code=409, detail="Tenant ID already exists") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "status": "created",
        "tenant_id": payload.tenant_id.strip().lower(),
        "name": payload.name.strip(),
    }


@app.post("/admin/tenants/{tenant_id}/disable")
async def admin_disable_tenant(
    tenant_id: str,
    actor: dict = Depends(require_scope("super_admin")),
):
    updated = _persistent_user_store().disable_tenant(tenant_id, actor=actor["sub"])
    if not updated:
        raise HTTPException(status_code=404, detail="Tenant not found")
    return {"status": "disabled", "tenant_id": tenant_id}


@app.get("/admin/users")
async def admin_list_users(_: dict = Depends(require_scope("super_admin"))):
    return {"users": _persistent_user_store().list_users()}


@app.post("/admin/users", status_code=201)
async def admin_create_user(
    payload: UserCreateIn,
    actor: dict = Depends(require_scope("super_admin")),
):
    store = _persistent_user_store()
    try:
        store.create_user(
            username=payload.username,
            password=payload.password,
            role=payload.role,
            tenant_id=payload.tenant_id,
            actor=actor["sub"],
        )
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Username already exists") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "status": "created",
        "username": payload.username.strip(),
        "role": payload.role,
        "tenant_id": payload.tenant_id.strip(),
    }


@app.post("/admin/users/{username}/disable")
async def admin_disable_user(
    username: str,
    actor: dict = Depends(require_scope("super_admin")),
):
    if username == actor["sub"]:
        raise HTTPException(status_code=409, detail="You cannot disable your own Super Admin account")
    try:
        updated = _persistent_user_store().disable_user(username, actor=actor["sub"])
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if not updated:
        raise HTTPException(status_code=404, detail="User not found")
    return {"status": "disabled", "username": username}


@app.post("/admin/users/{username}/password")
async def admin_reset_user_password(
    username: str,
    payload: PasswordResetIn,
    actor: dict = Depends(require_scope("super_admin")),
):
    try:
        updated = _persistent_user_store().reset_password(
            username,
            payload.password,
            actor=actor["sub"],
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if not updated:
        raise HTTPException(status_code=404, detail="User not found")
    return {"status": "password_reset", "username": username}


@app.get("/admin/audit")
async def admin_audit_events(
    limit: int = 100,
    _: dict = Depends(require_scope("super_admin")),
):
    if limit < 1 or limit > 200:
        raise HTTPException(status_code=422, detail="limit must be between 1 and 200")
    return {"events": _persistent_user_store().list_audit(limit)}



def _broker_account_store() -> BrokerAccountStore:
    if os.getenv("VERCEL") == "1" and not os.getenv("DATABASE_URL", "").strip():
        raise HTTPException(
            status_code=503,
            detail="Broker account storage requires PostgreSQL; configure DATABASE_URL",
        )
    try:
        return BrokerAccountStore()
    except (OSError, RuntimeError, ValueError, sqlite3.Error, psycopg.Error) as exc:
        raise HTTPException(status_code=503, detail="Broker account storage is unavailable") from exc


def _require_personal_broker_access(user: dict, *, write: bool = False) -> tuple[str, str]:
    tenant_id = user.get("tenant_id")
    username = user.get("sub")
    if not tenant_id or not username:
        raise HTTPException(status_code=403, detail="A tenant-scoped user account is required")
    if write and user.get("role") not in {"tenant_admin", "trader"}:
        raise HTTPException(status_code=403, detail="Only tenant admins and traders may manage broker accounts")
    return tenant_id, username


@app.get("/my/broker-accounts/audit")
async def my_broker_account_audit(
    limit: int = 100,
    user: dict = Depends(require_scope("read")),
):
    tenant_id, username = _require_personal_broker_access(user)
    return {
        "events": _broker_account_store().list_audit(
            tenant_id=tenant_id, owner_username=username, limit=limit
        )
    }


@app.get("/my/broker-accounts")
async def my_broker_accounts(user: dict = Depends(require_scope("read"))):
    tenant_id, username = _require_personal_broker_access(user)
    return {
        "accounts": _broker_account_store().list_accounts(
            tenant_id=tenant_id, owner_username=username
        )
    }


@app.get("/my/broker-accounts/runtime-status")
async def my_broker_runtime_status(user: dict = Depends(require_scope("read"))):
    tenant_id, username = _require_personal_broker_access(user)
    store = _broker_account_store()
    stored_accounts = store.list_accounts(tenant_id=tenant_id, owner_username=username)
    for account in stored_accounts:
        profile = store.get_risk_profile(
            account_ref=account["account_ref"], tenant_id=tenant_id, owner_username=username
        )
        account["risk_config"] = profile or TenantRiskConfig().__dict__
    try:
        runtimes = await tenant_runtime_registry.sync_owned_accounts(
            stored_accounts, tenant_id=tenant_id, owner_username=username
        )
    except (PermissionError, RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=409, detail="Broker runtime state needs administrative reconciliation") from exc
    return {"runtimes": runtimes, "trading_enabled": False}


@app.post("/my/broker-accounts", status_code=201)
async def add_my_broker_account(
    payload: BrokerAccountCreateIn,
    user: dict = Depends(require_scope("read")),
):
    tenant_id, username = _require_personal_broker_access(user, write=True)
    try:
        account = _broker_account_store().add_account(
            tenant_id=tenant_id,
            owner_username=username,
            broker=payload.broker,
            api_key=payload.api_key,
            api_secret=payload.api_secret,
            mode=payload.mode,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail="Credential encryption is not configured") from exc
    try:
        default_risk = TenantRiskConfig()
        saved_risk = _broker_account_store().save_risk_profile(
            account_ref=account["account_ref"], tenant_id=tenant_id,
            owner_username=username, config=default_risk,
        )
        if saved_risk is None:
            raise RuntimeError("new broker account risk profile could not be persisted")
        tenant_runtime_registry.ensure_registered(
            account_ref=account["account_ref"], tenant_id=tenant_id,
            owner_username=username, broker=account["broker"], mode=account["mode"],
            risk_config=default_risk,
        )
    except (PermissionError, RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=409, detail="Broker account was stored but runtime registration failed closed") from exc
    return account


@app.get("/my/broker-accounts/{account_ref}/risk")
async def get_my_broker_account_risk(
    account_ref: str,
    user: dict = Depends(require_scope("read")),
):
    tenant_id, username = _require_personal_broker_access(user)
    store = _broker_account_store()
    owned = next((item for item in store.list_accounts(
        tenant_id=tenant_id, owner_username=username
    ) if item["account_ref"] == account_ref and item["status"] == "stored"), None)
    if owned is None:
        raise HTTPException(status_code=404, detail="Broker account not found")
    profile = store.get_risk_profile(
        account_ref=account_ref, tenant_id=tenant_id, owner_username=username
    )
    if profile is None:
        profile = store.save_risk_profile(
            account_ref=account_ref, tenant_id=tenant_id,
            owner_username=username, config=TenantRiskConfig(),
        )
    try:
        tenant_runtime_registry.ensure_registered(
            account_ref=account_ref, tenant_id=tenant_id, owner_username=username,
            broker=owned["broker"], mode=owned["mode"],
            risk_config=TenantRiskConfig(**profile),
        )
    except (PermissionError, RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=409, detail="Runtime risk profile needs reconciliation") from exc
    return {"account_ref": account_ref, "risk_profile": profile}


@app.put("/my/broker-accounts/{account_ref}/risk")
async def update_my_broker_account_risk(
    account_ref: str,
    payload: BrokerRiskProfileIn,
    user: dict = Depends(require_scope("read")),
):
    tenant_id, username = _require_personal_broker_access(user, write=True)
    store = _broker_account_store()
    owned = next((item for item in store.list_accounts(
        tenant_id=tenant_id, owner_username=username
    ) if item["account_ref"] == account_ref and item["status"] == "stored"), None)
    if owned is None:
        raise HTTPException(status_code=404, detail="Broker account not found")
    try:
        new_profile = TenantRiskConfig(**payload.dict())
        previous = store.get_risk_profile(
            account_ref=account_ref, tenant_id=tenant_id, owner_username=username
        ) or TenantRiskConfig().__dict__
        tenant_runtime_registry.ensure_registered(
            account_ref=account_ref, tenant_id=tenant_id, owner_username=username,
            broker=owned["broker"], mode=owned["mode"],
            risk_config=TenantRiskConfig(**previous),
        )
        tenant_runtime_registry.configure_risk(
            account_ref, tenant_id=tenant_id, owner_username=username,
            risk_config=new_profile,
        )
        saved = store.save_risk_profile(
            account_ref=account_ref, tenant_id=tenant_id,
            owner_username=username, config=new_profile,
        )
        if saved is None:
            tenant_runtime_registry.configure_risk(
                account_ref, tenant_id=tenant_id, owner_username=username,
                risk_config=TenantRiskConfig(**previous),
            )
            raise HTTPException(status_code=404, detail="Broker account not found")
    except HTTPException:
        raise
    except (PermissionError, RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (sqlite3.Error, psycopg.Error, OSError) as exc:
        raise HTTPException(status_code=503, detail="Risk profile storage is unavailable") from exc
    return {"account_ref": account_ref, "risk_profile": saved}


@app.delete("/my/broker-accounts/{account_ref}")
async def revoke_my_broker_account(
    account_ref: str,
    user: dict = Depends(require_scope("read")),
):
    tenant_id, username = _require_personal_broker_access(user, write=True)
    store = _broker_account_store()
    # Check owner-scoped persistence before consulting the in-memory runtime
    # registry. Otherwise a different tenant user can distinguish an account
    # registered by someone else through a runtime PermissionError (409).
    owned_refs = {
        item["account_ref"]
        for item in store.list_accounts(
            tenant_id=tenant_id, owner_username=username
        )
    }
    if account_ref not in owned_refs:
        raise HTTPException(status_code=404, detail="Broker account not found")
    try:
        await tenant_runtime_registry.revoke_if_registered(
            account_ref, tenant_id=tenant_id, owner_username=username
        )
    except (PermissionError, RuntimeError) as exc:
        raise HTTPException(status_code=409, detail="Runtime could not be safely stopped; broker account was not revoked") from exc
    revoked = store.delete_account(
        account_ref=account_ref, tenant_id=tenant_id, owner_username=username
    )
    if not revoked:
        raise HTTPException(status_code=404, detail="Broker account not found")
    return {"status": "revoked_locally", "account_ref": account_ref}


@app.get("/accounts")
async def list_accounts(_: dict = Depends(require_scope("admin"))):
    return {"accounts": accounts.list_accounts()}


@app.get("/accounts/{account_id}/state")
async def account_state(account_id: str, _: dict = Depends(require_scope("admin"))):
    managed = accounts.accounts.get(account_id)
    if managed is None:
        raise HTTPException(status_code=404, detail=f"Account {account_id} not found")

    state = portfolio_state.get(account_id)
    if state is None:
        return {
            "account_id": account_id,
            "broker": managed.adapter.account.broker,
            "balances": {},
            "positions": {},
            "confirmed": False,
        }

    return {
        "account_id": state.account_id,
        "broker": state.broker,
        "balances": state.balances,
        "positions": state.positions,
        "confirmed": state.confirmed,
    }



@app.get("/market")
async def market(symbol: str = "BTCUSDT", _: dict = Depends(require_scope("admin"))):
    managed = accounts.accounts.get(settings.binance_account_id)
    if managed is None:
        raise HTTPException(status_code=404, detail="Binance account is not registered")
    tick = await managed.adapter.get_market_tick(symbol.upper())
    if tick is None:
        raise HTTPException(status_code=503, detail=f"Market data unavailable for {symbol.upper()}")
    return {
        "broker": tick.broker,
        "symbol": tick.symbol,
        "price": tick.price,
        "bid": tick.bid,
        "ask": tick.ask,
        "spread_pct": tick.spread_pct,
        "volume": tick.volume,
        "timestamp": tick.timestamp.isoformat(),
    }

@app.get("/market-intelligence")
async def market_intelligence(_: dict = Depends(require_scope("admin"))):
    managed = accounts.accounts.get(settings.binance_account_id)
    if managed is None:
        raise HTTPException(status_code=404, detail="Binance account is not registered")
    try:
        symbols = await managed.adapter.get_market_universe(
            limit=settings.market_intelligence_max_symbols
        )
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Binance public market universe is unavailable") from exc
    if not symbols:
        raise HTTPException(status_code=503, detail="No eligible Binance Spot USDT markets were returned")
    service = MarketIntelligenceService(
        candle_provider=managed.adapter.get_candles,
        symbols=symbols,
    )
    result = await service.snapshot()
    result["universe"] = {
        "source": "Binance Spot public exchangeInfo + 24h ticker",
        "selection": "highest quote-volume active USDT pairs",
        "requested_limit": settings.market_intelligence_max_symbols,
        "returned_symbols": len(symbols),
    }
    if not result["markets"]:
        raise HTTPException(status_code=503, detail="No market intelligence data is currently available")
    return result


@app.get("/portfolio")
async def portfolio(_: dict = Depends(require_scope("admin"))):
    state = portfolio_state.get(settings.binance_account_id)
    if state is None:
        raise HTTPException(status_code=503, detail="Portfolio state unavailable")
    return {
        "account_id": state.account_id,
        "broker": state.broker,
        "balances": state.balances,
        "positions": state.positions,
        "confirmed": state.confirmed,
    }

@app.get("/risk/snapshot")
async def risk_snapshot(_: dict = Depends(require_scope("admin"))):
    state = portfolio_state.get(settings.binance_account_id)
    if state is None or not state.confirmed:
        raise HTTPException(status_code=503, detail="Reconciled portfolio state unavailable")
    prices = market_data.price_map("BINANCE")
    snapshot = risk_snapshot_provider.build(state, prices=prices)
    if snapshot is None:
        raise HTTPException(status_code=503, detail="Risk snapshot unavailable")
    return {
        "account_id": snapshot.account_id,
        "equity": snapshot.equity,
        "cash": snapshot.cash,
        "realized_pnl": snapshot.realized_pnl,
        "unrealized_pnl": snapshot.unrealized_pnl,
        "daily_start_equity": snapshot.daily_start_equity,
        "daily_loss_pct": snapshot.daily_loss_pct,
        "open_positions": snapshot.open_positions,
        "limits": {
            "risk_per_trade_pct": risk_engine.max_risk_per_trade_pct,
            "daily_loss_pct": risk_engine.max_daily_loss_pct,
            "max_open_positions": risk_engine.max_open_positions,
        },
    }

@app.get("/orders/pending")
async def orders_pending(_: dict = Depends(require_scope("admin"))):
    account_id = settings.binance_account_id
    managed = accounts.accounts.get(account_id)
    if managed is None:
        raise HTTPException(status_code=404, detail="Binance account is not registered")
    return {
        "account_id": account_id,
        "orders": [
            {
                "broker": item.broker,
                "account_id": item.account_id,
                "client_order_id": item.client_order_id,
                "symbol": item.symbol,
                "side": item.side,
                "quantity": item.quantity,
            }
            for item in pending_orders.list_account(
                account_id,
                managed.adapter.account.broker,
            )
        ],
    }


@app.get("/orders/history")
async def orders_history(_: dict = Depends(require_scope("admin"))):
    lifecycle = order_router.lifecycle
    return {"orders": [
        {
            "broker": item.broker,
            "account_id": item.account_id,
            "client_order_id": item.client_order_id,
            "status": item.status.value,
            "symbol": item.symbol,
            "executed_quantity": item.executed_quantity,
            "average_price": item.average_price,
            "broker_order_id": item.broker_order_id,
            "side": item.side,
            "last_fill_quantity": item.last_fill_quantity,
            "last_fill_price": item.last_fill_price,
        }
        for item in lifecycle.snapshot()
    ] if lifecycle is not None else []}


@app.get("/strategy/signal")
async def strategy_signal(symbol: str = "BTCUSDT", _: dict = Depends(require_scope("admin"))):
    managed = accounts.accounts.get(settings.binance_account_id)
    if managed is None:
        raise HTTPException(status_code=404, detail="Binance account is not registered")
    rows = await managed.adapter.get_candles(symbol.upper(), "1m", 60)
    if len(rows) < 45:
        raise HTTPException(status_code=503, detail="Not enough candles for strategy evaluation")
    decision = strategy_engine.evaluate([Candle(**row) for row in rows])
    indicators = decision.indicators
    return {
        "symbol": symbol.upper(),
        "signal": decision.signal.value,
        "confidence": decision.confidence,
        "regime": decision.regime.value,
        "model_score": decision.model_score,
        "ai_probability": decision.ai_probability,
        "stop_price": decision.stop_price,
        "take_profit_price": decision.take_profit_price,
        "reason": decision.reason,
        "indicators": {
            "ema_fast": indicators.ema_fast if indicators else None,
            "ema_slow": indicators.ema_slow if indicators else None,
            "rsi": indicators.rsi if indicators else None,
            "atr_pct": indicators.atr_pct if indicators else None,
            "adx": indicators.adx if indicators else None,
            "volume_ratio": indicators.volume_ratio if indicators else None,
            "momentum_pct": indicators.momentum_pct if indicators else None,
        },
    }

@app.get("/risk")
async def risk(_: dict = Depends(require_scope("admin"))):
    return {
        "max_risk_per_trade_pct": risk_engine.max_risk_per_trade_pct,
        "max_daily_loss_pct": risk_engine.max_daily_loss_pct,
        "max_open_positions": risk_engine.max_open_positions,
        "max_total_exposure_pct": risk_engine.max_total_exposure_pct,
        "max_symbol_exposure_pct": risk_engine.max_symbol_exposure_pct,
        "live_trading_enabled": execution_gate.live_trading_enabled,
        "live_trading_authorized": execution_gate.live_trading_authorized,
    }


@app.post("/orders/test")
async def test_order(payload: OrderIn, _: dict = Depends(require_scope("admin"))):
    from .order_models import OrderRequest, OrderSide, OrderType
    try:
        side = OrderSide(payload.side.upper())
        order_type = OrderType(payload.order_type.upper())
        order = OrderRequest(
            client_order_id=payload.client_order_id,
            symbol=payload.symbol.upper(),
            side=side,
            quantity=payload.quantity,
            order_type=order_type,
            limit_price=payload.limit_price,
            metadata=payload.metadata,
        )
        # Until per-user account ownership is implemented, keep execution single-account and admin-only.
        # Never trust an API client to select another global broker account.
        requested_account_id = payload.metadata.get("account_id")
        if requested_account_id and str(requested_account_id) != settings.binance_account_id:
            raise HTTPException(status_code=403, detail="Account is not available to this API session")
        account_id = settings.binance_account_id
        managed = accounts.accounts.get(account_id)
        if managed is not None and managed.adapter.account.mode.upper() == "LIVE":
            raise HTTPException(
                status_code=403,
                detail="Direct order endpoint is disabled for LIVE; use the guarded strategy runner",
            )
        return await order_router.route(str(account_id), order)
    except (ValueError, KeyError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc



@app.websocket("/ws/events")
async def events_socket(websocket: WebSocket):
    token = websocket.query_params.get("token")
    try:
        if not token:
            await websocket.close(code=4401)
            return
        from .auth import decode_access_token
        claims = decode_access_token(token)
        if "admin" not in claims.get("scopes", []):
            await websocket.close(code=4403)
            return
    except Exception:
        await websocket.close(code=4401)
        return

    await websocket.accept()
    queue = event_bus.subscribe()
    try:
        await websocket.send_json({"event_type": "connected", "payload": {"trading_mode": settings.trading_mode.upper()}})
        while True:
            event = await queue.get()
            await websocket.send_json(EventBus.serialize(event))
    except WebSocketDisconnect:
        pass
    finally:
        event_bus.unsubscribe(queue)

@app.get("/bot/status")
async def bot_status(_: dict = Depends(require_scope("admin"))):
    managed = accounts.accounts.get(settings.binance_account_id)
    state = portfolio_state.get(settings.binance_account_id)
    return {
        "enabled": bool(strategy_runner and strategy_runner.enabled),
        "runner_active": strategy_task is not None and not strategy_task.done(),
        "trading_mode": managed.adapter.account.mode if managed else settings.trading_mode.upper(),
        "account_confirmed": bool(state and state.confirmed),
        "kill_switch": kill_switch.global_enabled,
    }


@app.post("/bot/start")
async def bot_start(_: dict = Depends(require_scope("admin"))):
    if not settings.run_trading_worker:
        raise HTTPException(status_code=503, detail="Always-on trading worker is disabled by server configuration")
    if not settings.scalping_enabled:
        raise HTTPException(status_code=403, detail="Scalping strategy is disabled by server configuration")
    if strategy_runner is None:
        raise HTTPException(status_code=503, detail="Strategy runner is unavailable")
    managed = accounts.accounts.get(settings.binance_account_id)
    if managed is None:
        raise HTTPException(status_code=404, detail="Binance account is not registered")
    mode = managed.adapter.account.mode.upper()
    if mode == "LIVE" and not settings.live_trading_enabled:
        raise HTTPException(status_code=403, detail="LIVE trading is disabled")
    if mode == "LIVE" and not settings.live_trading_authorized:
        raise HTTPException(status_code=403, detail="LIVE trading is not explicitly authorized")
    if mode not in {"TESTNET", "LIVE"}:
        raise HTTPException(status_code=400, detail=f"Bot cannot start in {mode} mode")
    state = portfolio_state.get(settings.binance_account_id)
    if state is None or not state.confirmed:
        raise HTTPException(status_code=409, detail="Broker state is not reconciled; bot remains stopped")
    if kill_switch.global_enabled:
        raise HTTPException(status_code=409, detail="Global kill switch is active; reset it before starting the bot")
    strategy_runner.enabled = True
    return {
        "status": "started",
        "enabled": True,
        "trading_mode": mode,
        "account_confirmed": True,
    }


@app.post("/bot/stop")
async def bot_stop(_: dict = Depends(require_scope("admin"))):
    if strategy_runner is not None:
        strategy_runner.enabled = False
    return {"status": "stopped", "enabled": False}


@app.post("/kill-switch/stop")
async def stop(_: dict = Depends(require_scope("admin"))):
    # Emergency stop must disarm the strategy as well as block order routing.
    # Resetting the kill switch must never silently resume an enabled strategy.
    if strategy_runner is not None:
        strategy_runner.enabled = False
    kill_switch.stop_all()
    return {"status": "stopped", "bot_enabled": False}


@app.post("/kill-switch/reset")
async def reset(_: dict = Depends(require_scope("admin"))):
    if strategy_runner is not None and strategy_runner.enabled:
        raise HTTPException(
            status_code=409,
            detail="Stop the strategy before resetting the kill switch",
        )
    kill_switch.resume()
    execution_circuit.reset()
    return {"status": "reset", "bot_enabled": False, "execution_circuit": execution_circuit.snapshot()}
