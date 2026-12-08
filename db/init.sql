CREATE TABLE IF NOT EXISTS alerts (
    id text PRIMARY KEY,
    title text NOT NULL,
    severity text NOT NULL CHECK (severity IN ('low', 'medium', 'high', 'critical')),
    source_ip inet NOT NULL,
    destination_ip inet NOT NULL,
    detector text NOT NULL CHECK (detector IN ('rule', 'ml')),
    status text NOT NULL CHECK (status IN ('open', 'reviewed')),
    ts timestamptz NOT NULL,
    description text NOT NULL,
    recommendation text NOT NULL
);

CREATE TABLE IF NOT EXISTS devices (
    id text PRIMARY KEY,
    name text NOT NULL,
    ip inet NOT NULL,
    mac macaddr NOT NULL,
    os text NOT NULL,
    "authorization" text NOT NULL CHECK ("authorization" IN ('authorized', 'unknown')),
    status text NOT NULL DEFAULT 'offline' CHECK (status IN ('online', 'offline')),
    last_seen timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS flows (
    id text PRIMARY KEY,
    source_ip inet NOT NULL,
    source_port integer NOT NULL CHECK (source_port BETWEEN 0 AND 65535),
    destination_ip inet NOT NULL,
    destination_port integer NOT NULL CHECK (destination_port BETWEEN 0 AND 65535),
    protocol text NOT NULL,
    packets bigint NOT NULL CHECK (packets >= 0),
    bytes bigint NOT NULL CHECK (bytes >= 0),
    classification text NOT NULL CHECK (classification IN ('benign', 'suspicious')),
    ml_score real NOT NULL DEFAULT 0,
    last_seen timestamptz NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS devices_mac_unique ON devices (mac);

CREATE TABLE IF NOT EXISTS replay_status (
    id integer PRIMARY KEY CHECK (id = 1),
    completed_at timestamptz NOT NULL
);