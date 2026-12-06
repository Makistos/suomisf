-- Migration 059: Tags on book series
--
-- A series carries tags as works and stories do, so a whole series (a
-- Kirjasarja) can be given adaptations (Sovitukset) once.
-- Design: suomisf-ui docs/ui-redesign/pages/sovitukset.md.

CREATE TABLE IF NOT EXISTS suomisf.bookseriestag (
    bookseries_id INTEGER NOT NULL
        REFERENCES suomisf.bookseries(id),
    tag_id INTEGER NOT NULL REFERENCES suomisf.tag(id),
    PRIMARY KEY (bookseries_id, tag_id)
);

CREATE INDEX IF NOT EXISTS bookseriestag_tag_id_idx
    ON suomisf.bookseriestag (tag_id);

GRANT SELECT, INSERT, UPDATE, DELETE ON suomisf.bookseriestag TO mep;
