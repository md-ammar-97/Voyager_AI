CREATE TABLE IF NOT EXISTS delivery_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    delivery_id UUID NOT NULL REFERENCES delivery_requests(id) ON DELETE CASCADE,
    attempt INT NOT NULL DEFAULT 1,
    channel TEXT NOT NULL,
    status TEXT NOT NULL,
    error_message TEXT,
    provider_response JSONB,
    duration_ms INT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_delivery_logs_delivery_id ON delivery_logs(delivery_id);
