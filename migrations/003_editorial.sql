CREATE TABLE drafts (
    id uuid PRIMARY KEY,
    profile text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('blog', 'community', 'outreach')),
    locale text NOT NULL,
    title text NOT NULL,
    body text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    approved_at timestamptz
);
CREATE INDEX recent_profile_drafts ON drafts (profile, created_at DESC);
