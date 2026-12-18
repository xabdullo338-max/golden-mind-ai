from dataclasses import dataclass
from typing import Any
from .brokers.base import BrokerAdapter
from .order_models import OrderRequest
from .tenant_runtime import TenantRiskConfig

@dataclass
class ManagedAccount:
    adapter: BrokerAdapter
    enabled: bool = True
    tenant_id: str | None = None
    owner_username: str | None = None
    risk_config: TenantRiskConfig | None = None

class AccountManager:
    def __init__(self):
        self.accounts: dict[str, ManagedAccount] = {}

    def register(
        self, adapter: BrokerAdapter, *, tenant_id: str | None = None,
        owner_username: str | None = None,
        risk_config: TenantRiskConfig | None = None,
    ):
        account_id = adapter.account.account_id
        if account_id in self.accounts:
            raise ValueError("Account ID already registered")
        tenant = tenant_id.strip() if tenant_id else None
        owner = owner_username.strip() if owner_username else None
        if bool(tenant) != bool(owner):
            raise ValueError("tenant_id and owner_username must be provided together")
        if tenant is not None and (len(tenant) > 100 or len(owner or "") > 80):
            raise ValueError("account owner identity is invalid")
        if risk_config is not None and not isinstance(risk_config, TenantRiskConfig):
            raise ValueError("risk_config must be a validated TenantRiskConfig")
        self.accounts[account_id] = ManagedAccount(
            adapter, tenant_id=tenant, owner_username=owner, risk_config=risk_config
        )

    def enable(self, account_id: str):
        self.accounts[account_id].enabled = True

    def disable(self, account_id: str):
        self.accounts[account_id].enabled = False

    def assert_order_owner(
        self, account_id: str, *, tenant_id: str | None = None,
        owner_username: str | None = None,
    ) -> None:
        managed = self.accounts.get(account_id)
        if managed is None:
            raise KeyError(account_id)
        supplied_tenant = tenant_id.strip() if tenant_id else None
        supplied_owner = owner_username.strip() if owner_username else None
        if managed.tenant_id is not None:
            if supplied_tenant != managed.tenant_id or supplied_owner != managed.owner_username:
                raise PermissionError("broker account is not owned by this tenant user")
        elif supplied_tenant is not None or supplied_owner is not None:
            raise PermissionError("unowned platform account cannot be claimed by a tenant user")

    def list_accounts(self) -> list[dict[str, Any]]:
        return [
            {"account_id": m.adapter.account.account_id,
             "broker": m.adapter.account.broker,
             "mode": m.adapter.account.mode,
             "enabled": m.enabled,
             "tenant_id": m.tenant_id,
             "owner_username": m.owner_username,
             "risk_config": m.risk_config}
            for m in self.accounts.values()
        ]

    async def broadcast_order(self, order: OrderRequest) -> list[dict[str, Any]]:
        """Block fan-out execution until explicit per-tenant authorization exists.

        Broadcasting one signal to every registered broker account is unsafe:
        account registration does not imply that the account owner consented to
        the same order. Call order_to(account_id, order) after authorization.
        """
        raise RuntimeError(
            "Broadcast orders are disabled; select and authorize one account explicitly"
        )

    async def order_to(
        self, account_id: str, order: OrderRequest, *,
        tenant_id: str | None = None, owner_username: str | None = None,
    ) -> dict[str, Any]:
        order.validate()
        managed = self.accounts[account_id]
        self.assert_order_owner(
            account_id, tenant_id=tenant_id, owner_username=owner_username
        )
        if not managed.enabled:
            raise RuntimeError(f"Account {account_id} is disabled")
        return await managed.adapter.place_order(
            order.symbol, order.side.value, order.quantity,
            order_type=order.order_type.value,
            client_order_id=order.client_order_id,
            limit_price=order.limit_price,
            metadata=order.metadata,
        )
