CREATE TABLE IF NOT EXISTS delivery_requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    request_id UUID NOT NULL REFERENCES trip_requests(id) ON DELETE CASCADE,
    email TEXT,
    telegram_chat_id TEXT,
    status TEXT NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued','rendering','sending','delivered','failed')),
    attempts INT NOT NULL DEFAULT 0,
    last_error TEXT,
    queued_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    rendering_started_at TIMESTAMPTZ,
    sending_started_at TIMESTAMPTZ,
    delivered_at TIMESTAMPTZ,
    channels_requested TEXT[] NOT NULL DEFAULT '{}',
    channels_delivered TEXT[] NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_delivery_requests_request_id ON delivery_requests(request_id);
CREATE INDEX IF NOT EXISTS idx_delivery_requests_status_active
    ON delivery_requests(status)
    WHERE status IN ('queued', 'rendering', 'sending');
