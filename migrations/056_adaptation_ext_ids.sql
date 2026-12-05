-- Migration 056: Sovitukset, other sites' ids of an adaptation
--
-- ext_ids: the ids a Wikidata item records for sites that are shown as links
-- on the adaptation's line, e.g. {"elonet": "115493", "archive": "lost_world"}
-- (Elonet P2346; Internet Archive P724, the free copy with most downloads).
-- An Elonet or Internet Archive link on a work joins the line whose ids match.
-- Design: suomisf-ui docs/ui-redesign/pages/sovitukset.md, "Lisää sovitus".

ALTER TABLE suomisf.adaptation ADD COLUMN IF NOT EXISTS ext_ids JSONB NOT NULL DEFAULT '{}';
