-- Migration 064: add the Newbery Medal (Newbery-mitali)
--
-- The American Library Association's award for children's literature,
-- given since 1922. Its winners are imported from English Wikipedia
-- (impl_award_import.WIKIPEDIA_AWARD_SOURCES["Newbery-mitali"]; the Honor
-- books in the same table are left out), so the name must match that key.
-- Idempotent: safe to run on a server where it was already created.

INSERT INTO suomisf.award (name, description, domestic)
SELECT 'Newbery-mitali',
       'Newbery-mitali (engl. Newbery Medal) on Yhdysvalloissa '
       'lastenkirjallisuudelle jaettava palkinto. Mitali on nimetty '
       'englantilaisen kirjailijan ja kustantajan John Newberyn (1713–1767) '
       'mukaan, ja se on jaettu vuosittain vuodesta 1922. Voittajan valitsee '
       'American Library Associationin lastenkirjastojaosto (ALSC).',
       false
WHERE NOT EXISTS (
    SELECT 1 FROM suomisf.award a WHERE a.name = 'Newbery-mitali'
);

-- The "Paras nuortenkirja" category, as Carnegie-mitali (looked up by name
-- so the ids need not match across databases).
INSERT INTO suomisf.awardcategories (award_id, category_id)
SELECT a.id, c.id
FROM suomisf.award a, suomisf.awardcategory c
WHERE a.name = 'Newbery-mitali'
  AND c.name = 'Paras nuortenkirja'
  AND NOT EXISTS (
      SELECT 1 FROM suomisf.awardcategories ac
      WHERE ac.award_id = a.id AND ac.category_id = c.id
  );

INSERT INTO suomisf.awardlink (award_id, link, description)
SELECT a.id, l.link, l.description
FROM suomisf.award a,
     (VALUES ('https://www.ala.org/alsc/awardsgrants/bookmedia/newbery', 'Newbery Medal'),
             ('https://en.wikipedia.org/wiki/Newbery_Medal', 'Wikipedia'),
             ('https://fi.wikipedia.org/wiki/Newbery-mitali', 'Wikipedia (suomi)')) AS l(link, description)
WHERE a.name = 'Newbery-mitali'
  AND NOT EXISTS (
      SELECT 1 FROM suomisf.awardlink x WHERE x.award_id = a.id AND x.link = l.link
  );
