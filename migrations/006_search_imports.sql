CREATE TABLE search_imports (
    profile text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('queries', 'pages')),
    rows jsonb NOT NULL,
    imported_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (profile, kind)
);
