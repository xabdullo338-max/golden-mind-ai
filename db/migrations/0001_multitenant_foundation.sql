-- Golden Mind AI: PostgreSQL multi-tenant foundation (migration draft v1)
-- Apply only after DATABASE_URL + migration runner are configured.
-- The API must set app.tenant_id and app.platform_admin for EACH transaction.
-- Never expose encrypted_secret or raw credential material through API responses.

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS tenants (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 2 AND 120),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','suspended','closed')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    email TEXT,
    disabled BOOLEAN NOT NULL DEFAULT FALSE,
    platform_role TEXT NOT NULL DEFAULT 'user' CHECK (platform_role IN ('user','platform_admin')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS users_username_ci_uq ON users (lower(username));
CREATE UNIQUE INDEX IF NOT EXISTS users_email_ci_uq ON users (lower(email)) WHERE email IS NOT NULL;

CREATE TABLE IF NOT EXISTS tenant_memberships (
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    role TEXT NOT NULL CHECK (role IN ('tenant_admin','trader','viewer')),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','suspended','removed')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, user_id)
);
CREATE INDEX IF NOT EXISTS tenant_memberships_user_idx ON tenant_memberships(user_id, status);

CREATE TABLE IF NOT EXISTS invitations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
    created_by UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    token_hash TEXT NOT NULL UNIQUE,
    role TEXT NOT NULL CHECK (role IN ('tenant_admin','trader','viewer')),
    expires_at TIMESTAMPTZ NOT NULL,
    redeemed_at TIMESTAMPTZ,
    redeemed_by UUID REFERENCES users(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK ((redeemed_at IS NULL) = (redeemed_by IS NULL))
);
CREATE INDEX IF NOT EXISTS invitations_tenant_idx ON invitations(tenant_id, expires_at);

CREATE TABLE IF NOT EXISTS broker_accounts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
    broker TEXT NOT NULL CHECK (broker IN ('BINANCE_SPOT')),
    label TEXT NOT NULL CHECK (length(trim(label)) BETWEEN 1 AND 80),
    environment TEXT NOT NULL CHECK (environment IN ('PAPER','TESTNET','LIVE')),
    api_key_ciphertext TEXT NOT NULL,
    api_secret_ciphertext TEXT NOT NULL,
    api_key_fingerprint TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','verified','disabled','error')),
    live_authorized BOOLEAN NOT NULL DEFAULT FALSE,
    created_by UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id),
    UNIQUE (tenant_id, broker, api_key_fingerprint)
);
CREATE INDEX IF NOT EXISTS broker_accounts_tenant_idx ON broker_accounts(tenant_id, status);

CREATE TABLE IF NOT EXISTS strategy_configs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
    name TEXT NOT NULL,
    strategy_key TEXT NOT NULL,
    config JSONB NOT NULL DEFAULT '{}'::jsonb,
    enabled BOOLEAN NOT NULL DEFAULT FALSE,
    created_by UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id)
);

CREATE TABLE IF NOT EXISTS bot_instances (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
    broker_account_id UUID NOT NULL,
    strategy_config_id UUID,
    mode TEXT NOT NULL CHECK (mode IN ('PAPER','TESTNET','LIVE')),
    state TEXT NOT NULL DEFAULT 'stopped' CHECK (state IN ('stopped','starting','running','stopping','error')),
    live_authorized BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (tenant_id, broker_account_id) REFERENCES broker_accounts(tenant_id, id),
    FOREIGN KEY (tenant_id, strategy_config_id) REFERENCES strategy_configs(tenant_id, id),
    UNIQUE (tenant_id, id)
);
CREATE INDEX IF NOT EXISTS bot_instances_tenant_idx ON bot_instances(tenant_id, state);

CREATE TABLE IF NOT EXISTS tenant_audit_events (
    id BIGSERIAL PRIMARY KEY,
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
    actor_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    event_type TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS tenant_audit_events_tenant_time_idx ON tenant_audit_events(tenant_id, created_at DESC);

-- Row Level Security is defense in depth; API authorization remains mandatory.
DO $$
DECLARE t TEXT;
BEGIN
  FOREACH t IN ARRAY ARRAY['tenant_memberships','invitations','broker_accounts','strategy_configs','bot_instances','tenant_audit_events']
  LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format(
      'CREATE POLICY tenant_isolation ON %I USING (tenant_id = NULLIF(current_setting(''app.tenant_id'', true), '''')::uuid OR current_setting(''app.platform_admin'', true) = ''true'') WITH CHECK (tenant_id = NULLIF(current_setting(''app.tenant_id'', true), '''')::uuid OR current_setting(''app.platform_admin'', true) = ''true'')',
      t
    );
  END LOOP;
END $$;

-- Users are global identities. Tenant membership must be checked before issuing
-- a tenant-scoped token. Do not grant application roles unrestricted table access.
