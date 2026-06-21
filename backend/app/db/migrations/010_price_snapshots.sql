-- Epic R15: Live Pricing
-- Caches live OTA price lookups to avoid redundant API calls.
-- hotel_data: city + area hash, fx_rate: currency pair.

CREATE TABLE IF NOT EXISTS price_snapshots (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    snapshot_key TEXT NOT NULL,         -- e.g. "hotel:Tokyo:Shinjuku" or "fx:USD:JPY"
    snapshot_type TEXT NOT NULL,        -- hotel_data | fx_rate | routing | activity_pricing
    data JSONB NOT NULL,                -- raw tool response
    source TEXT NOT NULL DEFAULT 'live',-- live | cache | fallback
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,    -- enforced by background sweep
    request_id UUID,                    -- which plan triggered this fetch (nullable)
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_price_snapshots_key
    ON price_snapshots(snapshot_key);

CREATE INDEX IF NOT EXISTS idx_price_snapshots_type
    ON price_snapshots(snapshot_type, fetched_at DESC);

-- Tracks when a saved plan's prices have drifted since last check (>15% delta)
CREATE TABLE IF NOT EXISTS price_alerts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    request_id UUID NOT NULL REFERENCES trip_requests(id) ON DELETE CASCADE,
    category TEXT NOT NULL,             -- stay | transport | food | activities
    item_name TEXT NOT NULL,
    original_amount NUMERIC(10,2) NOT NULL,
    current_amount NUMERIC(10,2) NOT NULL,
    delta_pct NUMERIC(5,2) NOT NULL,
    currency TEXT NOT NULL DEFAULT 'USD',
    checked_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    dismissed_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_price_alerts_request_id ON price_alerts(request_id);
