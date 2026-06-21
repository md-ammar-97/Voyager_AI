ALTER TABLE trip_requests
    ADD COLUMN IF NOT EXISTS delivery_email TEXT,
    ADD COLUMN IF NOT EXISTS delivery_telegram_chat_id TEXT,
    ADD COLUMN IF NOT EXISTS delivery_requested_at TIMESTAMPTZ;
