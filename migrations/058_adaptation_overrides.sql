-- Migration 058: Sovitukset, details typed by hand (Muokkaa sovituksia)
--
-- overrides: fields an admin typed over what the source says, e.g.
-- {"directors": ["David Lynch"], "year_start": 1984}. A key present is an
-- override (an empty list or null too); reads never touch it. Shared by every
-- work whose line uses the row. Rows of never-read sources (an IMDb, Elonet
-- or Internet Archive link that matches no read item) exist only to hold
-- overrides.
-- Design: suomisf-ui docs/ui-redesign/pages/sovitukset.md, "Wikipedia links
-- and Muokkaa sovituksia".

ALTER TABLE suomisf.adaptation ADD COLUMN IF NOT EXISTS overrides JSONB NOT NULL DEFAULT '{}';
ALTER TABLE suomisf.adaptation DROP CONSTRAINT IF EXISTS adaptation_source_check;
ALTER TABLE suomisf.adaptation ADD CONSTRAINT adaptation_source_check
    CHECK (source IN ('tmdb', 'wikidata', 'wikipedia', 'imdb', 'elonet', 'archive'));
