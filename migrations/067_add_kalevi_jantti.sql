-- Migration 067: add Kalevi Jäntin palkinto
--
-- Given every year since 1942 to young writers for a book. Its winners are
-- imported from Finnish Wikipedia
-- (impl_award_import.WIKIPEDIA_AWARD_SOURCES["Kalevi Jäntin palkinto"]), so
-- the name must match that key. It is one prize for any kind of literature
-- (novels, stories, poems, essays), which needs the new category "Paras
-- kaunokirjallinen teos".
-- Idempotent: safe to run on a server where it was already created.

INSERT INTO suomisf.awardcategory (name, type)
SELECT 'Paras kaunokirjallinen teos', 1
WHERE NOT EXISTS (
    SELECT 1 FROM suomisf.awardcategory c
    WHERE c.name = 'Paras kaunokirjallinen teos' AND c.type = 1
);

INSERT INTO suomisf.award (name, description, domestic)
SELECT 'Kalevi Jäntin palkinto',
       'Kalevi Jäntin palkinto on Kalevi Jäntin säätiön nuorille '
       'kirjailijoille vuosittain myöntämä kirjallisuuspalkinto. Säätiön '
       'perustivat vuonna 1942 WSOY:n pääjohtaja Jalmari Jäntti ja hänen '
       'vaimonsa Hildur Jäntti nuorena kuolleen poikansa Kalevin muistoksi.',
       true
WHERE NOT EXISTS (
    SELECT 1 FROM suomisf.award a WHERE a.name = 'Kalevi Jäntin palkinto'
);

INSERT INTO suomisf.awardcategories (award_id, category_id)
SELECT a.id, c.id
FROM suomisf.award a, suomisf.awardcategory c
WHERE a.name = 'Kalevi Jäntin palkinto'
  AND c.type = 1
  AND c.name = 'Paras kaunokirjallinen teos'
  AND NOT EXISTS (
      SELECT 1 FROM suomisf.awardcategories ac
      WHERE ac.award_id = a.id AND ac.category_id = c.id
  );

INSERT INTO suomisf.awardlink (award_id, link, description)
SELECT a.id, 'https://fi.wikipedia.org/wiki/Kalevi_J%C3%A4ntin_palkinto',
       'Wikipedia'
FROM suomisf.award a
WHERE a.name = 'Kalevi Jäntin palkinto'
  AND NOT EXISTS (
      SELECT 1 FROM suomisf.awardlink x
      WHERE x.award_id = a.id
        AND x.link = 'https://fi.wikipedia.org/wiki/Kalevi_J%C3%A4ntin_palkinto'
  );
