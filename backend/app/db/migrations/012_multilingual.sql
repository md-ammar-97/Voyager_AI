-- Epic R17: Multilingual Support

ALTER TABLE trip_requests
    ADD COLUMN IF NOT EXISTS locale TEXT DEFAULT 'en',
    ADD COLUMN IF NOT EXISTS output_language TEXT DEFAULT 'en';

ALTER TABLE itineraries
    ADD COLUMN IF NOT EXISTS locale TEXT DEFAULT 'en';

-- Cache translated itinerary outputs (LLM translation is expensive)
CREATE TABLE IF NOT EXISTS itinerary_translations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    itinerary_id UUID NOT NULL REFERENCES itineraries(id) ON DELETE CASCADE,
    locale TEXT NOT NULL,               -- e.g. 'ja', 'fr', 'de'
    translated_state JSONB NOT NULL,    -- full translated plan_state
    translated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (itinerary_id, locale)
);

CREATE INDEX IF NOT EXISTS idx_itinerary_translations_itinerary_id
    ON itinerary_translations(itinerary_id);
