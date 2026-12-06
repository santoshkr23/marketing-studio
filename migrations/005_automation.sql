CREATE TABLE campaign_automation (
    profile text PRIMARY KEY,
    enabled boolean NOT NULL,
    next_run timestamptz NOT NULL DEFAULT now(),
    status text NOT NULL DEFAULT 'waiting'
);

ALTER TABLE jobs ADD COLUMN automated boolean NOT NULL DEFAULT false;
ALTER TABLE jobs ADD COLUMN dismissed_at timestamptz;
CREATE INDEX automated_jobs_by_profile ON jobs (profile, state) WHERE automated;
