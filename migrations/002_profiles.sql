ALTER TABLE catalog DROP CONSTRAINT catalog_pkey;
ALTER TABLE catalog DROP CONSTRAINT catalog_id_check;
ALTER TABLE catalog DROP COLUMN id;
ALTER TABLE catalog ADD COLUMN profile text PRIMARY KEY DEFAULT 'pdftool4u';
ALTER TABLE content ADD COLUMN profile text NOT NULL DEFAULT 'pdftool4u';
ALTER TABLE content ADD COLUMN branding jsonb NOT NULL DEFAULT '{}';
ALTER TABLE jobs ADD COLUMN profile text NOT NULL DEFAULT 'pdftool4u';
DROP INDEX one_discovery_in_flight;
CREATE UNIQUE INDEX one_discovery_in_flight ON jobs (profile, kind)
WHERE kind = 'discover' AND state IN ('queued','running');
CREATE INDEX recent_profile_jobs ON jobs (profile, created_at DESC);
