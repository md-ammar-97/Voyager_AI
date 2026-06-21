-- Epic R18: Origin Flights + Visa

ALTER TABLE trip_requests
    ADD COLUMN IF NOT EXISTS origin_city TEXT,
    ADD COLUMN IF NOT EXISTS origin_country TEXT,
    ADD COLUMN IF NOT EXISTS passport_nationality TEXT,
    ADD COLUMN IF NOT EXISTS include_flights BOOLEAN DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS include_visa_check BOOLEAN DEFAULT FALSE;

-- Cache visa requirement lookups (nationality + destination)
CREATE TABLE IF NOT EXISTS visa_requirements_cache (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    passport_nationality TEXT NOT NULL, -- ISO 3166-1 alpha-2
    destination_country TEXT NOT NULL,
    entry_type TEXT,                    -- visa_free | visa_on_arrival | e_visa | visa_required
    cost_usd NUMERIC(8,2),
    processing_days_min INT,
    processing_days_max INT,
    official_embassy_url TEXT,
    data_source TEXT NOT NULL DEFAULT 'kb',
    valid_until TIMESTAMPTZ NOT NULL,   -- refresh monthly
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (passport_nationality, destination_country)
);

-- Cache flight route lookups (origin + destination + approx dates)
CREATE TABLE IF NOT EXISTS flight_route_cache (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    origin_iata TEXT NOT NULL,
    destination_iata TEXT NOT NULL,
    travel_month TEXT NOT NULL,         -- YYYY-MM
    min_price_usd NUMERIC(8,2),
    typical_duration_min INT,
    data_source TEXT NOT NULL DEFAULT 'estimate',
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,
    UNIQUE (origin_iata, destination_iata, travel_month)
);
