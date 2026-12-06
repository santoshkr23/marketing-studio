CREATE TABLE catalog (
    id integer PRIMARY KEY CHECK (id = 1),
    data jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE content (
    id uuid PRIMARY KEY,
    slug text NOT NULL,
    locale text NOT NULL,
    url text NOT NULL,
    title text NOT NULL,
    description text NOT NULL,
    cta text NOT NULL,
    script text NOT NULL,
    format text NOT NULL CHECK (format IN ('portrait', 'landscape')),
    recipe text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE jobs (
    id uuid PRIMARY KEY,
    content_id uuid REFERENCES content(id),
    kind text NOT NULL CHECK (kind IN ('discover', 'render')),
    queue text NOT NULL,
    state text NOT NULL DEFAULT 'queued' CHECK (state IN ('queued','running','succeeded','failed')),
    stage text,
    error text,
    attempts integer NOT NULL DEFAULT 0,
    available_at timestamptz NOT NULL DEFAULT now(),
    lease_until timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    approved_at timestamptz,
    UNIQUE(content_id)
);
CREATE INDEX jobs_claim ON jobs (queue, state, available_at);
CREATE INDEX jobs_expiry ON jobs (queue, lease_until) WHERE state = 'running';
CREATE UNIQUE INDEX one_discovery_in_flight ON jobs (kind) WHERE kind = 'discover' AND state IN ('queued','running');
