ALTER TABLE devices
    ADD COLUMN IF NOT EXISTS "authorization" text NOT NULL DEFAULT 'unknown'
    CHECK ("authorization" IN ('authorized', 'unknown'));
