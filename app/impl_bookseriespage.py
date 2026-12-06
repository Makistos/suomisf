"""
The new book series pages: the light list (GET /api/bookseriesindex) and a
series' facts and subseries (GET /api/bookseries/<id>/summary). The books
come from GET /api/bookindex?bookseries=<id> (series and Finnish orders).
GET /api/bookseries and /api/bookseries/<id> keep serving the current pages.
"""

from typing import Any, Dict, List

from sqlalchemy import func, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import selectinload

from app import app
from app.impl import ResponseType
from app.orm_decl import (Bookseries, Edition, Genre, Person, Publisher,
                          Tag, Work, WorkContributor, WorkGenre)
from app.route_helpers import new_session
from app.types import HttpResponseCode

WRITER = 1
TOP_AUTHORS = 3
TOP_PUBLISHERS = 3

# Every series below one (any depth), for the "and N in subseries" count.
DESCENDANTS = """
WITH RECURSIVE sub AS (
    SELECT id FROM bookseries WHERE parent_id = :id
    UNION SELECT b.id FROM bookseries b JOIN sub ON b.parent_id = sub.id
)
SELECT count(w.id) FROM sub JOIN work w ON w.bookseries_id = sub.id
"""


def _writers(session: Any, series_ids: List[int],
             limit: int) -> Dict[int, List[Dict[str, Any]]]:
    """The writers of each series' own works, most works first."""
    n = func.count(func.distinct(Work.id))
    rows = session.query(Work.bookseries_id, Person.id, Person.name,
                         Person.alt_name, n.label('n')) \
        .join(WorkContributor, WorkContributor.work_id == Work.id) \
        .join(Person, Person.id == WorkContributor.person_id) \
        .filter(WorkContributor.role_id == WRITER,
                Work.bookseries_id.in_(series_ids)) \
        .group_by(Work.bookseries_id, Person.id, Person.name,
                  Person.alt_name) \
        .order_by(Work.bookseries_id, n.desc(), Person.name).all()
    found: Dict[int, List[Dict[str, Any]]] = {}
    for sid, pid, name, alt, _ in rows:
        people = found.setdefault(sid, [])
        if len(people) < limit:
            people.append({'id': pid, 'name': name, 'alt_name': alt})
    return found


def bookseries_index() -> ResponseType:
    """
    Every book series with its parent, writers, number of works and the
    original years, without the works the current list loads (4 MB).

    Returns:
        ResponseType: [{id, name (trimmed), orig_name, partof: {id, name} |
        null, authors: [{id, name, alt_name}] (up to 3), works,
        first_year, last_year}] by name.
    """
    session = new_session()
    try:
        rows = session.query(
            Bookseries.id, Bookseries.name, Bookseries.orig_name,
            Bookseries.parent_id, func.count(Work.id).label('n'),
            func.min(Work.pubyear).label('first'),
            func.max(Work.pubyear).label('last')
        ).outerjoin(Work, Work.bookseries_id == Bookseries.id) \
            .group_by(Bookseries.id).all()
        names = {r.id: r.name.strip() for r in rows}
        writers = _writers(session, list(names), TOP_AUTHORS)
    except SQLAlchemyError as exp:
        app.logger.error(f'bookseries_index: {exp}')
        return ResponseType('bookseries_index: Tietokantavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    finally:
        session.close()
    data = sorted(({
        'id': r.id, 'name': names[r.id],
        'orig_name': (r.orig_name or '').strip() or None,
        'partof': ({'id': r.parent_id, 'name': names.get(r.parent_id, '')}
                   if r.parent_id else None),
        'authors': writers.get(r.id, []),
        'works': r.n, 'first_year': r.first, 'last_year': r.last,
    } for r in rows), key=lambda s: (s['name'].casefold(), s['id']))
    return ResponseType(data, HttpResponseCode.OK.value)


def bookseries_summary(series_id: str) -> ResponseType:
    """
    A book series' facts, genres and subseries.

    Returns:
        ResponseType: {id, name, orig_name, description, links, partof,
        authors (up to 3), works (its own), sub_works (in subseries at any
        depth), first_fi_year (the first Finnish printing of its works),
        publishers: [{id, name, works}] (of the works' first printings, up
        to 3), genres: [{abbr, name, works}], subseries: [{id, name,
        orig_name, works, sub_works, first_year, last_year}] (oldest
        first), tags: [{id, name, type: {id, name}}] (by name)}; 400 for
        a bad id, 404 for an unknown one.
    """
    if not str(series_id).isdigit():
        return ResponseType('Virheellinen kirjasarjan tunniste.',
                            HttpResponseCode.BAD_REQUEST.value)
    sid = int(series_id)
    session = new_session()
    try:
        series = session.query(Bookseries).options(
            selectinload(Bookseries.links),
            selectinload(Bookseries.partof),
            selectinload(Bookseries.subseries),
            selectinload(Bookseries.tags).selectinload(Tag.type)) \
            .filter(Bookseries.id == sid).first()
        if series is None:
            return ResponseType('Kirjasarjaa ei löydy.',
                                HttpResponseCode.NOT_FOUND.value)
        works = session.query(func.count(Work.id)) \
            .filter(Work.bookseries_id == sid).scalar()

        def below(s: int) -> int:
            return session.execute(text(DESCENDANTS), {'id': s}).scalar()
        first_fi = session.query(func.min(Edition.pubyear)) \
            .join(Work, Work.id == Edition.work_id) \
            .filter(Work.bookseries_id == sid).scalar()
        # each work's first printing (the earliest), and its publisher
        first_editions = session.query(
            Edition.work_id, func.min(Edition.pubyear).label('y')) \
            .join(Work, Work.id == Edition.work_id) \
            .filter(Work.bookseries_id == sid) \
            .group_by(Edition.work_id).subquery()
        pub_n = func.count(func.distinct(Edition.work_id))
        publishers = [{'id': p.id, 'name': p.name, 'works': p.n}
                      for p in session.query(Publisher.id, Publisher.name,
                                             pub_n.label('n'))
                      .join(Edition, Edition.publisher_id == Publisher.id)
                      .join(first_editions,
                            (first_editions.c.work_id == Edition.work_id) &
                            (first_editions.c.y == Edition.pubyear))
                      .group_by(Publisher.id, Publisher.name)
                      .order_by(pub_n.desc(), Publisher.name)
                      .limit(TOP_PUBLISHERS).all()]
        genre_n = func.count(func.distinct(Work.id))
        genres = [{'abbr': g.abbr, 'name': g.name, 'works': g.n}
                  for g in session.query(Genre.abbr, Genre.name,
                                         genre_n.label('n'))
                  .join(WorkGenre, WorkGenre.genre_id == Genre.id)
                  .join(Work, Work.id == WorkGenre.work_id)
                  .filter(Work.bookseries_id == sid)
                  .group_by(Genre.abbr, Genre.name)
                  .order_by(genre_n.desc(), Genre.name).all()]
        children = []
        for child in series.subseries or []:
            n, first, last = session.query(
                func.count(Work.id), func.min(Work.pubyear),
                func.max(Work.pubyear)).filter(
                Work.bookseries_id == child.id).one()
            children.append({
                'id': child.id, 'name': child.name.strip(),
                'orig_name': (child.orig_name or '').strip() or None,
                'works': n, 'sub_works': below(child.id),
                'first_year': first, 'last_year': last})
        # oldest first (bookseries.md); empty ones last
        children.sort(key=lambda c: (c['first_year'] is None,
                                     c['first_year'] or 0, c['name']))
        data = {
            'id': series.id, 'name': series.name.strip(),
            'orig_name': (series.orig_name or '').strip() or None,
            'description': series.description,
            'links': [{'link': li.link, 'description': li.description}
                      for li in series.links or []],
            'partof': ({'id': series.partof.id,
                        'name': series.partof.name.strip()}
                       if series.partof else None),
            'authors': _writers(session, [sid], TOP_AUTHORS).get(sid, []),
            'works': works, 'sub_works': below(sid),
            'first_fi_year': first_fi, 'publishers': publishers,
            'genres': genres, 'subseries': children,
            'tags': [{'id': t.id, 'name': t.name,
                      'type': ({'id': t.type.id, 'name': t.type.name}
                               if t.type else None)}
                     for t in sorted(series.tags or [],
                                     key=lambda t: t.name.lower())],
        }
    except SQLAlchemyError as exp:
        app.logger.error(f'bookseries_summary: {exp}')
        return ResponseType('bookseries_summary: Tietokantavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    finally:
        session.close()
    return ResponseType(data, HttpResponseCode.OK.value)
