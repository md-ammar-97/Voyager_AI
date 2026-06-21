CREATE TABLE IF NOT EXISTS run_traces (
  id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  request_id          UUID NOT NULL REFERENCES trip_requests(id),
  trace_id            TEXT,

  -- Timing
  started_at          TIMESTAMPTZ,
  completed_at        TIMESTAMPTZ,
  latency_total_ms    INT,
  latency_per_agent   JSONB,

  -- Cost
  cost_usd_total      NUMERIC(10,6),
  cost_usd_per_agent  JSONB,
  tokens_per_agent    JSONB,

  -- Quality
  repair_attempts     INT DEFAULT 0,
  final_status        TEXT,
  review_pass         BOOLEAN,
  review_score        NUMERIC(5,2),

  -- Tool usage
  tools_called        JSONB,
  fallbacks_used      TEXT[],

  created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_run_traces_request_id ON run_traces(request_id);
CREATE INDEX IF NOT EXISTS idx_run_traces_created_at ON run_traces(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_run_traces_final_status ON run_traces(final_status);
