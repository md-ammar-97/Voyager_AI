-- Epic R19: In-Trip Companion / Re-Planning

ALTER TABLE trip_requests
    ADD COLUMN IF NOT EXISTS trip_mode TEXT DEFAULT 'planning'
        CHECK (trip_mode IN ('planning', 'active', 'archived')),
    ADD COLUMN IF NOT EXISTS trip_started_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS current_day INT DEFAULT 1;

-- Tracks which days have been marked complete by the traveler
CREATE TABLE IF NOT EXISTS day_completions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    request_id UUID NOT NULL REFERENCES trip_requests(id) ON DELETE CASCADE,
    day_number INT NOT NULL,
    completed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    notes TEXT,                         -- traveler notes (optional)
    UNIQUE (request_id, day_number)
);

CREATE INDEX IF NOT EXISTS idx_day_completions_request_id ON day_completions(request_id);

-- Re-planning events (when traveler triggers "day got disrupted")
CREATE TABLE IF NOT EXISTS replan_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    original_request_id UUID NOT NULL REFERENCES trip_requests(id) ON DELETE CASCADE,
    new_request_id UUID REFERENCES trip_requests(id),
    day_number INT NOT NULL,
    trigger_reason TEXT NOT NULL,       -- weather | personal | other
    trigger_note TEXT,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'complete', 'failed')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_replan_events_original_request_id
    ON replan_events(original_request_id);
