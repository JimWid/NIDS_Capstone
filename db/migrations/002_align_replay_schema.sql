ALTER TABLE devices
    ADD COLUMN IF NOT EXISTS status text NOT NULL DEFAULT 'offline'
    CHECK (status IN ('online', 'offline'));

ALTER TABLE devices
    ALTER COLUMN status SET DEFAULT 'offline';

CREATE UNIQUE INDEX IF NOT EXISTS devices_mac_unique ON devices (mac);

ALTER TABLE flows
    ADD COLUMN IF NOT EXISTS ml_score real NOT NULL DEFAULT 0;

ALTER TABLE flows
    ALTER COLUMN ml_score SET DEFAULT 0;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = 'alerts'
          AND column_name = 'ts'
    ) THEN
        ALTER TABLE alerts ADD COLUMN ts timestamptz;

        IF EXISTS (
            SELECT 1
            FROM information_schema.columns
            WHERE table_schema = 'public'
              AND table_name = 'alerts'
              AND column_name = 'timestamp'
        ) THEN
            EXECUTE 'UPDATE alerts SET ts = timestamp WHERE ts IS NULL';
        END IF;

        UPDATE alerts SET ts = clock_timestamp() WHERE ts IS NULL;
        ALTER TABLE alerts ALTER COLUMN ts SET NOT NULL;
    END IF;
END
$$;

CREATE TABLE IF NOT EXISTS replay_status (
    id integer PRIMARY KEY CHECK (id = 1),
    completed_at timestamptz NOT NULL
);
