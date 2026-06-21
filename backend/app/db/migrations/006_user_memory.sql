-- Schema-only stub for Phase 1 personalisation; populated in V1.
CREATE TABLE IF NOT EXISTS user_memory (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id     UUID NOT NULL REFERENCES users(id),
  memory_type TEXT NOT NULL,  -- 'preference', 'avoidance', 'destination'
  value       TEXT NOT NULL,
  confidence  NUMERIC(3,2) DEFAULT 0.5,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_user_memory_user_id ON user_memory(user_id);
