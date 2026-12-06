-- Migration 060: Links on short stories
--
-- A short story carries links as works and book series do, so a story
-- tagged elokuva or tv-sarja can be given adaptations (Sovitukset).
-- Design: suomisf-ui docs/ui-redesign/pages/sovitukset.md.

CREATE TABLE IF NOT EXISTS suomisf.storylink (
    id SERIAL PRIMARY KEY,
    shortstory_id INTEGER NOT NULL
        REFERENCES suomisf.shortstory(id),
    link TEXT NOT NULL,
    description TEXT
);

CREATE INDEX IF NOT EXISTS storylink_shortstory_id_idx
    ON suomisf.storylink (shortstory_id);

GRANT SELECT, INSERT, UPDATE, DELETE ON suomisf.storylink TO mep;
GRANT USAGE, SELECT ON SEQUENCE suomisf.storylink_id_seq TO mep;
