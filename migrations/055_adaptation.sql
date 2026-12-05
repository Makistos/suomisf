-- Migration 055: Sovitukset, films and TV series connected to works
--
-- One row per item read from a source (a TMDb movie or series, or a
-- Wikidata film or series item), shared by every work that links it. Which
-- works and links are listed is worked out from worklink and the work's
-- tags on every request; these rows only cache what the sources said.
-- error: why the last read failed, or "ei elokuva eikä sarja..." for a
-- Wikidata item that is not a film or series (never shown, never re-read).
-- Design: suomisf-ui docs/ui-redesign/pages/sovitukset.md.

CREATE TABLE IF NOT EXISTS suomisf.adaptation (
    id SERIAL PRIMARY KEY,
    source VARCHAR(10) NOT NULL CHECK (source IN ('tmdb', 'wikidata')),
    source_id VARCHAR(40) NOT NULL,
    kind VARCHAR(4) CHECK (kind IN ('film', 'tv')),
    orig_title TEXT,
    title_fi TEXT,
    year_start INTEGER,
    year_end INTEGER,
    running BOOLEAN NOT NULL DEFAULT false,
    directors TEXT[] NOT NULL DEFAULT '{}',
    channels TEXT[] NOT NULL DEFAULT '{}',
    imdb_id VARCHAR(20),
    tmdb_id VARCHAR(30),
    fetched_at TIMESTAMP,
    error TEXT,
    UNIQUE (source, source_id)
);

-- tmdb_id (from Wikidata P4947/P4983) was added while the feature was in review.
ALTER TABLE suomisf.adaptation ADD COLUMN IF NOT EXISTS tmdb_id VARCHAR(30);

CREATE INDEX IF NOT EXISTS adaptation_imdb_id_idx ON suomisf.adaptation (imdb_id);
