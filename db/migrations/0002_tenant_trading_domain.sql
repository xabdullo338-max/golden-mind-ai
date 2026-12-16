-- Golden Mind AI: tenant trading domain and worker coordination.
-- Apply through scripts.migrate; never by API startup.

CREATE TABLE IF NOT EXISTS order_intents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
    bot_id UUID NOT NULL,
    idempotency_key TEXT NOT NULL CHECK (length(idempotency_key) BETWEEN 8 AND 128),
    client_order_id TEXT NOT NULL CHECK (length(client_order_id) BETWEEN 1 AND 64),
    symbol TEXT NOT NULL CHECK (symbol ~ '^[A-Z0-9]{5,20}$'),
    side TEXT NOT NULL CHECK (side IN ('BUY','SELL')),
    order_type TEXT NOT NULL CHECK (order_type IN ('MARKET','LIMIT')),
    quantity NUMERIC(28,12) NOT NULL CHECK (quantity > 0),
    limit_price NUMERIC(28,12) CHECK (limit_price IS NULL OR limit_price > 0),
    status TEXT NOT NULL DEFAULT 'accepted'
      CHECK (status IN ('accepted','queued','submitting','open','partially_filled','filled','cancel_pending','cancelled','rejected','unknown')),
    request_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (tenant_id, bot_id) REFERENCES bot_instances(tenant_id, id),
    UNIQUE (tenant_id, bot_id, idempotency_key),
    UNIQUE (tenant_id, bot_id, client_order_id),
    UNIQUE (tenant_id, id)
);
CREATE INDEX IF NOT EXISTS order_intents_tenant_status_idx ON order_intents(tenant_id, status, created_at DESC);

CREATE TABLE IF NOT EXISTS orders (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL,
    bot_id UUID NOT NULL,
    intent_id UUID NOT NULL,
    broker_order_id TEXT,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL CHECK (side IN ('BUY','SELL')),
    order_type TEXT NOT NULL CHECK (order_type IN ('MARKET','LIMIT')),
    status TEXT NOT NULL CHECK (status IN ('new','open','partially_filled','filled','cancelled','rejected','expired','unknown')),
    quantity NUMERIC(28,12) NOT NULL CHECK (quantity > 0),
    executed_quantity NUMERIC(28,12) NOT NULL DEFAULT 0 CHECK (executed_quantity >= 0),
    average_price NUMERIC(28,12) CHECK (average_price IS NULL OR average_price > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (tenant_id, bot_id) REFERENCES bot_instances(tenant_id, id),
    FOREIGN KEY (tenant_id, intent_id) REFERENCES order_intents(tenant_id, id),
    UNIQUE (tenant_id, id),
    UNIQUE (tenant_id, bot_id, broker_order_id)
);
CREATE INDEX IF NOT EXISTS orders_tenant_created_idx ON orders(tenant_id, created_at DESC);

CREATE TABLE IF NOT EXISTS fills (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL,
    order_id UUID NOT NULL,
    broker_fill_id TEXT NOT NULL,
    quantity NUMERIC(28,12) NOT NULL CHECK (quantity > 0),
    price NUMERIC(28,12) NOT NULL CHECK (price > 0),
    fee_amount NUMERIC(28,12) NOT NULL DEFAULT 0 CHECK (fee_amount >= 0),
    fee_asset TEXT,
    filled_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (tenant_id, order_id) REFERENCES orders(tenant_id, id),
    UNIQUE (tenant_id, order_id, broker_fill_id)
);
CREATE INDEX IF NOT EXISTS fills_tenant_time_idx ON fills(tenant_id, filled_at DESC);

CREATE TABLE IF NOT EXISTS worker_leases (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL,
    bot_id UUID NOT NULL,
    executor_id TEXT NOT NULL CHECK (length(executor_id) BETWEEN 1 AND 128),
    runtime_mode TEXT NOT NULL CHECK (runtime_mode IN ('LOCAL','SERVER')),
    lease_token_hash TEXT NOT NULL,
    lease_expires_at TIMESTAMPTZ NOT NULL,
    heartbeat_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (tenant_id, bot_id) REFERENCES bot_instances(tenant_id, id),
    UNIQUE (tenant_id, bot_id)
);
CREATE INDEX IF NOT EXISTS worker_leases_expiry_idx ON worker_leases(lease_expires_at);

CREATE TABLE IF NOT EXISTS outbox_events (
    id BIGSERIAL PRIMARY KEY,
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
    aggregate_type TEXT NOT NULL,
    aggregate_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    available_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    published_at TIMESTAMPTZ,
    attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS outbox_pending_idx ON outbox_events(available_at, id) WHERE published_at IS NULL;

DO $$
DECLARE t TEXT;
BEGIN
  FOREACH t IN ARRAY ARRAY['order_intents','orders','fills','worker_leases','outbox_events']
  LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format(
      'CREATE POLICY tenant_isolation ON %I USING (tenant_id = NULLIF(current_setting(''app.tenant_id'', true), '''')::uuid OR current_setting(''app.platform_admin'', true) = ''true'') WITH CHECK (tenant_id = NULLIF(current_setting(''app.tenant_id'', true), '''')::uuid OR current_setting(''app.platform_admin'', true) = ''true'')',
      t
    );
  END LOOP;
END $$;
