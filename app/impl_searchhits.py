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
from app.impl import ResponseType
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
    # Imported here: app.api imports the route modules.
    # pylint: disable-next=import-outside-toplevel
    from app.api import search_with_fts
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
