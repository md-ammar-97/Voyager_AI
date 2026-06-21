CREATE TABLE IF NOT EXISTS trip_requests (
  id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  original_request_id UUID REFERENCES trip_requests(id),
  user_id             UUID REFERENCES users(id),
  version             INT NOT NULL DEFAULT 1,

  user_brief          TEXT NOT NULL,
  status              TEXT NOT NULL DEFAULT 'pending',

  -- Parsed constraints (denormalised for queries)
  destination         TEXT,
  duration_days       INT,
  cities              TEXT[],
  budget_amount       NUMERIC(12,2),
  budget_currency     TEXT DEFAULT 'USD',
  preferences         TEXT[],
  avoidances          TEXT[],
  travelers           INT DEFAULT 1,
  dates_start         DATE,
  dates_end           DATE,
  feasibility         TEXT DEFAULT 'feasible',

  -- Cost tracking
  cost_usd_total      NUMERIC(10,4),
  latency_total_ms    INT,

  -- Delivery columns (Phase 1)
  delivery_email              TEXT,
  delivery_telegram_chat_id   TEXT,
  delivery_requested_at       TIMESTAMPTZ,

  created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_trip_requests_user_id ON trip_requests(user_id);
CREATE INDEX IF NOT EXISTS idx_trip_requests_original ON trip_requests(original_request_id);
CREATE INDEX IF NOT EXISTS idx_trip_requests_status ON trip_requests(status);
CREATE INDEX IF NOT EXISTS idx_trip_requests_created_at ON trip_requests(created_at DESC);
