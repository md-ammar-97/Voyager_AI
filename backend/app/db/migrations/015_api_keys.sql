-- Epic B2B: API Key Authentication and Usage Billing

CREATE TABLE IF NOT EXISTS api_keys (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    key_hash TEXT NOT NULL UNIQUE,      -- SHA-256 of the raw key — never store plaintext
    key_prefix TEXT NOT NULL,           -- first 8 chars for display (e.g. "vgr_a1b2")
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    label TEXT,                         -- e.g. "Production", "Staging"
    tier TEXT NOT NULL DEFAULT 'free'
        CHECK (tier IN ('free', 'pro', 'enterprise')),
    rate_limit_per_min INT NOT NULL DEFAULT 10,
    rate_limit_per_day INT NOT NULL DEFAULT 100,
    plans_generated INT NOT NULL DEFAULT 0,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_used_at TIMESTAMPTZ,
    expires_at TIMESTAMPTZ,             -- null = never expires
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_api_keys_user_id ON api_keys(user_id);
CREATE INDEX IF NOT EXISTS idx_api_keys_key_prefix ON api_keys(key_prefix);

-- Per-key usage log (daily rollup)
CREATE TABLE IF NOT EXISTS api_key_usage (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    api_key_id UUID NOT NULL REFERENCES api_keys(id) ON DELETE CASCADE,
    date DATE NOT NULL DEFAULT CURRENT_DATE,
    plans_generated INT NOT NULL DEFAULT 0,
    api_calls INT NOT NULL DEFAULT 0,
    cost_usd NUMERIC(10,4) NOT NULL DEFAULT 0,
    UNIQUE (api_key_id, date)
);

CREATE INDEX IF NOT EXISTS idx_api_key_usage_key_date ON api_key_usage(api_key_id, date DESC);

-- Add api_key_id to trip_requests for attribution
ALTER TABLE trip_requests
    ADD COLUMN IF NOT EXISTS api_key_id UUID REFERENCES api_keys(id) ON DELETE SET NULL;
