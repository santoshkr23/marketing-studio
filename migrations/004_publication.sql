CREATE TABLE publications (
    id uuid PRIMARY KEY,
    job_id uuid NOT NULL REFERENCES jobs(id),
    platform text NOT NULL CHECK (platform IN ('youtube','facebook','instagram','pinterest')),
    state text NOT NULL DEFAULT 'queued' CHECK (state IN ('queued','publishing','succeeded','needs_review')),
    remote_id text,
    error text,
    created_at timestamptz NOT NULL DEFAULT now(),
    started_at timestamptz,
    UNIQUE(job_id, platform)
);
CREATE INDEX queued_publications ON publications (created_at) WHERE state = 'queued';
