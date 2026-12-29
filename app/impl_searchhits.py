"""
Search hits with the facts the new search box and results page show
(GET /api/searchhits): the year, the work or story type, the editors of
a work without an author, a cover thumbnail and a title for magazine
issues (docs/ui-redesign/pages/search.md in suomisf-ui). The same
full-text search as GET /api/search/<pattern>, which keeps serving the
current results page unchanged.
"""

from collections import defaultdict
from typing import Any, Dict, List, Optional

import bleach
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app import app
from app.impl import ResponseType, SearchResult
from app.route_helpers import new_session
from app.thumbnails import thumb_src
from app.types import HttpResponseCode

DEFAULT_LIMIT = 50
MAX_LIMIT = 500
MIN_LENGTH = 3
EDITOR_ROLE = 3

# One query per type, each for a list of ids: a page of hits never needs
# more than these few round trips.
_WORKS = """
SELECT w.id, w.pubyear AS year, wt.name AS kind,
  (SELECT string_agg(p.name, ' & ' ORDER BY p.name)
   FROM workcontributor wc JOIN person p ON p.id = wc.person_id
   WHERE wc.work_id = w.id AND wc.role_id = :editor) AS editors,
  COALESCE(
    (SELECT ei.image_src FROM editionimage ei
     WHERE ei.id = w.cover_image_id),
    (SELECT ei.image_src FROM edition e
     JOIN editionimage ei ON ei.edition_id = e.id
     WHERE e.work_id = w.id AND ei.image_src <> ''
     ORDER BY e.pubyear NULLS LAST, e.editionnum NULLS LAST,
              e.version NULLS LAST, ei.id LIMIT 1)) AS image
FROM work w LEFT JOIN worktype wt ON wt.id = w.type
WHERE w.id = ANY(:ids)
"""
_EDITIONS = """
SELECT e.id, e.pubyear AS year, wt.name AS kind,
  (SELECT string_agg(p.name, ' & ' ORDER BY p.name)
   FROM workcontributor wc JOIN person p ON p.id = wc.person_id
   WHERE wc.work_id = e.work_id AND wc.role_id = :editor) AS editors,
  (SELECT ei.image_src FROM editionimage ei
   WHERE ei.edition_id = e.id AND ei.image_src <> ''
   ORDER BY ei.id LIMIT 1) AS image
FROM edition e JOIN work w ON w.id = e.work_id
LEFT JOIN worktype wt ON wt.id = w.type
WHERE e.id = ANY(:ids)
"""
_STORIES = """
SELECT s.id, s.pubyear AS year, st.name AS kind
FROM shortstory s LEFT JOIN storytype st ON st.id = s.story_type
WHERE s.id = ANY(:ids)
"""
_PEOPLE = """
SELECT p.id, p.dob, p.dod FROM person p WHERE p.id = ANY(:ids)
"""
_ISSUES = """
SELECT i.id, i.year, i.number, i.number_extra, i.count, i.cover_number,
  i.image_src AS image, m.name AS magazine
FROM issue i JOIN magazine m ON m.id = i.magazine_id
WHERE i.id = ANY(:ids)
"""


class BadParameter(Exception):
    """A parameter that can't be used."""


def _limit(params: Dict[str, str]) -> int:
    raw = params.get('limit')
    if raw in (None, ''):
        return DEFAULT_LIMIT
    try:
        value = int(str(raw))
    except ValueError as exp:
        raise BadParameter('limit') from exp
    if not 1 <= value <= MAX_LIMIT:
        raise BadParameter('limit')
    return value


def _thumb(image: Optional[str]) -> Optional[str]:
    return thumb_src(image) if image else None


def issue_title(row: Any) -> str:
    """'Portti 2/2001', or the issue's cover number or count without one."""
    number = row.number if row.number is not None else row.count
    if number is None:
        number = row.cover_number
    label = f'{number}{row.number_extra or ""}' if number is not None \
        else ''
    if label and row.year:
        label = f'{label}/{row.year}'
    elif row.year:
        label = str(row.year)
    return f'{row.magazine} {label}'.strip()


def _facts(session: Any, ids: Dict[str, List[int]]) -> Dict[tuple, dict]:
    """(type, id) → the extra fields of that hit."""
    facts: Dict[tuple, dict] = {}

    def rows(sql: str, kind: str) -> List[Any]:
        if not ids.get(kind):
            return []
        return session.execute(text(sql), {'ids': ids[kind],
                                           'editor': EDITOR_ROLE}).all()

    for kind, sql in (('work', _WORKS), ('edition', _EDITIONS)):
        for r in rows(sql, kind):
            facts[(kind, r.id)] = {'year': r.year, 'kind': r.kind,
                                   'editors': r.editors or '',
                                   'img': _thumb(r.image)}
    for r in rows(_STORIES, 'shortstory'):
        facts[('shortstory', r.id)] = {'year': r.year, 'kind': r.kind}
    for r in rows(_PEOPLE, 'person'):
        facts[('person', r.id)] = {'dob': r.dob, 'dod': r.dod}
    for r in rows(_ISSUES, 'issue'):
        facts[('issue', r.id)] = {'year': r.year, 'title': issue_title(r),
                                  'img': _thumb(r.image)}
    return facts


def search_with_fts(session: Any, search_term: str,
                    titles_only: bool = False) -> SearchResult:
    """
    Search using PostgreSQL full-text search across multiple tables.

    Args:
        session: Database session
        search_term (str): The search term to query
        titles_only (bool): When True, only match the title/name field of each
            entity (not descriptions, bios, etc.).

    Returns:
        SearchResult: List of search results with consistent format
    """
    from sqlalchemy import text

    sql = """
    WITH query AS (
      SELECT plainto_tsquery('voikko', :search_term) AS q
    )

    SELECT * FROM (
    SELECT
      w.id,
      w.title,
      w.description AS desc,
      'work' AS table,
      ts_rank(w.fts, q.q) AS rank,
      1 AS table_order,
      (ts_rank(w.fts, q.q) * 10.0 + (12 - 1)
       + CASE WHEN to_tsvector('voikko', w.title) @@ q.q
              THEN 5.0 ELSE 0.0 END
       + CASE WHEN w.title ~* ('\\m' || :search_term || '\\M')
              THEN 10.0 ELSE 0.0 END
       + CASE WHEN to_tsvector('voikko', COALESCE(w.author_str, '')) @@ q.q
              THEN 8.0 ELSE 0.0 END) AS combined_score,
      (SELECT string_agg(p.name, ', ' ORDER BY p.name)
       FROM workcontributor wc
       JOIN person p ON p.id = wc.person_id
       WHERE wc.work_id = w.id AND wc.role_id = 1) AS author
    FROM work w, query q
    WHERE w.fts @@ q.q

    UNION ALL

    SELECT
      e.id,
      e.title,
      '' AS desc,
      'edition' AS table,
      ts_rank(e.fts, q.q) AS rank,
      2 AS table_order,
      (ts_rank(e.fts, q.q) * 10.0 + (12 - 2)) AS combined_score,
      (SELECT string_agg(p.name, ', ' ORDER BY p.name)
       FROM workcontributor wc
       JOIN person p ON p.id = wc.person_id
       WHERE wc.work_id = e.work_id AND wc.role_id = 1) AS author
    FROM edition e, query q
    WHERE e.fts @@ q.q
      AND NOT EXISTS (
        SELECT 1 FROM work w2, query q2
        WHERE w2.fts @@ q2.q AND w2.title = e.title
      )

    UNION ALL

    SELECT
      p.id,
      p.name AS title,
      p.bio AS desc,
      'person' AS table,
      ts_rank(p.fts, q.q) AS rank,
      3 AS table_order,
      (ts_rank(p.fts, q.q) * 10.0 + (12 - 3)
       + CASE WHEN to_tsvector('voikko', p.name) @@ q.q
              THEN 5.0 ELSE 0.0 END
       + CASE WHEN p.name ~* ('\\m' || :search_term || '\\M')
              THEN 10.0 ELSE 0.0 END) AS combined_score,
      '' AS author
    FROM person p, query q
    WHERE p.fts @@ q.q

    UNION ALL

    SELECT
      s.id,
      s.title,
      '' AS desc,
      'shortstory' AS table,
      ts_rank(s.fts, q.q) AS rank,
      4 AS table_order,
      (ts_rank(s.fts, q.q) * 10.0 + (12 - 4)) AS combined_score,
      (SELECT string_agg(p.name, ', ' ORDER BY p.name)
       FROM storycontributor sc
       JOIN person p ON p.id = sc.person_id
       WHERE sc.shortstory_id = s.id AND sc.role_id = 1) AS author
    FROM shortstory s, query q
    WHERE s.fts @@ q.q

    UNION ALL

    SELECT
      t.id,
      t.name AS title,
      t.description AS desc,
      'tag' AS table,
      ts_rank(t.fts, q.q) AS rank,
      5 AS table_order,
      (ts_rank(t.fts, q.q) * 10.0 + (12 - 5)) AS combined_score,
      '' AS author
    FROM tag t, query q
    WHERE t.fts @@ q.q

    UNION ALL

    SELECT
      bs.id,
      bs.name AS title,
      '' AS desc,
      'bookseries' AS table,
      ts_rank(bs.fts, q.q) AS rank,
      6 AS table_order,
      (ts_rank(bs.fts, q.q) * 10.0 + (12 - 6)) AS combined_score,
      '' AS author
    FROM bookseries bs, query q
    WHERE bs.fts @@ q.q

    UNION ALL

    SELECT
      ps.id,
      ps.name AS title,
      '' AS desc,
      'pubseries' AS table,
      ts_rank(ps.fts, q.q) AS rank,
      7 AS table_order,
      (ts_rank(ps.fts, q.q) * 10.0 + (12 - 7)) AS combined_score,
      '' AS author
    FROM pubseries ps, query q
    WHERE ps.fts @@ q.q

    UNION ALL

    SELECT
      pub.id,
      pub.name AS title,
      pub.description AS desc,
      'publisher' AS table,
      ts_rank(pub.fts, q.q) AS rank,
      8 AS table_order,
      (ts_rank(pub.fts, q.q) * 10.0 + (12 - 8)) AS combined_score,
      '' AS author
    FROM publisher pub, query q
    WHERE pub.fts @@ q.q

    UNION ALL

    SELECT
      m.id,
      m.name AS title,
      m.description AS desc,
      'magazine' AS table,
      ts_rank(m.fts, q.q) AS rank,
      9 AS table_order,
      (ts_rank(m.fts, q.q) * 10.0 + (12 - 9)) AS combined_score,
      '' AS author
    FROM magazine m, query q
    WHERE m.fts @@ q.q

    UNION ALL

    SELECT
      i.id,
      i.title,
      i.notes AS desc,
      'issue' AS table,
      ts_rank(i.fts, q.q) AS rank,
      10 AS table_order,
      (ts_rank(i.fts, q.q) * 10.0 + (12 - 10)) AS combined_score,
      '' AS author
    FROM issue i, query q
    WHERE i.fts @@ q.q

    UNION ALL

    SELECT
      a.id,
      a.name AS title,
      a.description AS desc,
      'award' AS table,
      ts_rank(a.fts, q.q) AS rank,
      11 AS table_order,
      (ts_rank(a.fts, q.q) * 10.0 + (12 - 11)) AS combined_score,
      '' AS author
    FROM award a, query q
    WHERE a.fts @@ q.q
    ) AS combined

    -- Order by relevance score, boosted by trigram similarity between the
    -- raw search term and the title/name. This lifts exact/near title
    -- matches above ones that only share a voikko compound part (e.g.
    -- "maailma" -> "ilma", so a search for "yläilmoissa" ranks the actual
    -- work first and sinks the "maailma" titles) without filtering anything
    -- out, so voikko morphology is preserved.
    ORDER BY
        (combined_score + word_similarity(:search_term, title) * 12.0) DESC,
        title;

    -- ROLLBACK: to restore the previous "people always first" ordering,
    -- replace the ORDER BY above with the one below.
    -- ORDER BY (CASE WHEN table_order = 3 THEN 0 ELSE 1 END),
    --          combined_score DESC, title;
    """

    if titles_only:
        # Restrict matching to each entity's title/name field(s). The indexed
        # `X.fts @@ q` prefilter is kept for speed; the added condition
        # refines it to title/name matches only. Person also gets alt_name
        # and other_names ("Vaihtoehtoinen nimi" / "Muut nimet") since those
        # hold real names of pseudonyms and other alternate name forms - a
        # titles-only search for a person's real or alternate name should
        # still find them even though 'name' itself doesn't match.
        title_fields = {
            'w': ['title'], 'e': ['title'],
            'p': ['name', 'alt_name', 'other_names'],
            's': ['title'], 't': ['name'],
            'bs': ['name'], 'ps': ['name'], 'pub': ['name'], 'm': ['name'],
            'i': ['title'], 'a': ['name'],
        }
        for alias, fields in title_fields.items():
            condition = ' OR '.join(
                f"to_tsvector('voikko', COALESCE({alias}.{field}, '')) @@ q.q"
                for field in fields
            )
            sql = sql.replace(
                f"WHERE {alias}.fts @@ q.q",
                f"WHERE {alias}.fts @@ q.q AND ({condition})",
            )

    query = text(sql)

    try:
        result = session.execute(query, {'search_term': search_term})
        rows = result.fetchall()

        # Convert to the expected format matching current SearchResult
        formatted_results = []
        for row in rows:
            formatted_results.append({
                'id': row[0],
                'img': '',
                'header': row[1],
                'description': row[2] or '',
                'type': row[3],
                'score': float(row[6]),  # Use combined_score for consistency
                'author': row[7] or ''
            })

        return formatted_results

    except Exception as e:
        app.logger.error(f'search_with_fts: Database error: {e}')
        return []


def search_hits(params: Dict[str, str]) -> ResponseType:
    """
    The site search with each hit's facts.

    Args:
        params: q (the term, 3 characters or more), titles (1: names and
            titles only), limit (1-500, default 50).

    Returns:
        ResponseType: {total, counts: {type: n}, hits: [...]}; total and
        counts cover every hit, hits the best `limit` by score. Each hit has
        the fields of GET /api/search/<pattern> plus year, kind (work, story
        type), editors (works and printings), img (a cover thumbnail), dob
        and dod (people); issues get a header when theirs is empty.
        400 for a short term or a bad limit.
    """
    try:
        term = bleach.clean(str(params.get('q', ''))).strip()
        if len(term) < MIN_LENGTH:
            raise BadParameter('q')
        limit = _limit(params)
        titles_only = params.get('titles', '') in ('1', 'true', 'yes')
        session = new_session()
        try:
            found = search_with_fts(session, term, titles_only)
            counts: Dict[str, int] = defaultdict(int)
            for hit in found:
                counts[hit['type']] += 1
            hits = [dict(h) for h in found[:limit]]
            ids: Dict[str, List[int]] = defaultdict(list)
            for hit in hits:
                ids[hit['type']].append(hit['id'])
            facts = _facts(session, ids)
        finally:
            session.close()
        for hit in hits:
            extra = facts.get((hit['type'], hit['id']), {})
            title = extra.pop('title', None)
            if title and not (hit.get('header') or '').strip():
                hit['header'] = title
            if extra.get('img'):
                hit['img'] = extra['img']
            extra.pop('img', None)
            hit.update(extra)
        return ResponseType({'total': len(found), 'counts': dict(counts),
                             'hits': hits}, HttpResponseCode.OK.value)
    except BadParameter as exp:
        return ResponseType(f'Virheellinen parametri: {exp}',
                            HttpResponseCode.BAD_REQUEST.value)
    except SQLAlchemyError as exp:
        app.logger.error(f'search_hits: {exp}')
        return ResponseType('Tietokantavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
