CREATE TABLE IF NOT EXISTS itineraries (
  id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  request_id          UUID NOT NULL REFERENCES trip_requests(id),
  version             INT NOT NULL DEFAULT 1,

  plan_state          JSONB NOT NULL,

  -- Denormalised for queries / analytics
  destination         TEXT,
  duration_days       INT,
  cities              TEXT[],
  estimated_total     NUMERIC(12,2),
  currency            TEXT DEFAULT 'USD',
  review_pass         BOOLEAN,
  review_score        NUMERIC(5,2),
  final_status        TEXT,

  -- Share / export
  share_token         TEXT UNIQUE,
  share_expires_at    TIMESTAMPTZ,

  created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_itineraries_request_id ON itineraries(request_id);
CREATE INDEX IF NOT EXISTS idx_itineraries_share_token ON itineraries(share_token) WHERE share_token IS NOT NULL;
