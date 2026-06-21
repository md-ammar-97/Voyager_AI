CREATE TABLE IF NOT EXISTS booking_clicks (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  request_id  UUID REFERENCES trip_requests(id),
  user_id     UUID REFERENCES users(id),
  click_id    TEXT UNIQUE NOT NULL,
  partner     TEXT NOT NULL,
  item_name   TEXT,
  item_type   TEXT,
  city        TEXT,
  booking_url TEXT,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_booking_clicks_request_id ON booking_clicks(request_id);
CREATE INDEX IF NOT EXISTS idx_booking_clicks_partner ON booking_clicks(partner);
CREATE INDEX IF NOT EXISTS idx_booking_clicks_created_at ON booking_clicks(created_at DESC);
