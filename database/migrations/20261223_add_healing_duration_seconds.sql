ALTER TABLE healing_events
ADD COLUMN IF NOT EXISTS healing_duration_seconds NUMERIC NULL;
