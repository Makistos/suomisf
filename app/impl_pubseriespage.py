"""
The new publisher series pages: the light list (GET /api/pubseriesindex),
a series' facts (GET /api/pubseries/<id>/summary) and its editions one page
at a time (GET /api/pubseries/<id>/editions), with the publisher page's
edition rows. GET /api/pubseries and /api/pubseries/<id> keep serving the
current pages.
"""

from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import selectinload

from app import app
from app.impl import ResponseType
from app.impl_bookindex import BadParameter, _int, _own_marks
from app.impl_publisherpage import (DEFAULT_ROWS, ROWS, _filtered,
                                    _own_counts, _row)
from app.orm_decl import (Bookseries, Edition, EditionContributor, Genre,
                          Person, Publisher, Pubseries, Work,
                          WorkContributor, WorkGenre)
from app.route_helpers import new_session
from app.types import HttpResponseCode

SORTS = ('series', 'author', 'title', 'oldest', 'newest')
WRITER = 1
TOP_AUTHORS = 10


def _series_id(value: str) -> int:
    if not str(value).isdigit():
        raise BadParameter('id')
    return int(value)


def _not_found() -> ResponseType:
    return ResponseType('Kustantajan sarjaa ei löydy.',
                        HttpResponseCode.NOT_FOUND.value)


def pubseries_index() -> ResponseType:
    """
    Every publisher series with its publisher, number of books and years,
    without the editions the current list loads (4 MB).

    Returns:
        ResponseType: [{id, name (trimmed), publisher: {id, name},
        editions, first_year, last_year}] by name.
    """
    session = new_session()
    try:
        rows = session.query(
            Pubseries.id, Pubseries.name, Publisher.id.label('pid'),
            Publisher.name.label('pname'),
            func.count(Edition.id).label('n'),
            func.min(Edition.pubyear).label('first'),
            func.max(Edition.pubyear).label('last')
        ).join(Publisher, Publisher.id == Pubseries.publisher_id) \
            .outerjoin(Edition, Edition.pubseries_id == Pubseries.id) \
            .group_by(Pubseries.id, Pubseries.name, Publisher.id,
                      Publisher.name).all()
    except SQLAlchemyError as exp:
        app.logger.error(f'pubseries_index: {exp}')
        return ResponseType('pubseries_index: Tietokantavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    finally:
        session.close()
    # a name stored with a leading tab sorted first (pubseries.md)
    data = sorted(({
        'id': r.id, 'name': r.name.strip(),
        'publisher': {'id': r.pid, 'name': r.pname},
        'editions': r.n, 'first_year': r.first, 'last_year': r.last,
    } for r in rows), key=lambda s: (s['name'].casefold(), s['id']))
    return ResponseType(data, HttpResponseCode.OK.value)


def pubseries_summary(series_id: str) -> ResponseType:
    """
    A publisher series' facts, genres and most frequent authors.

    Returns:
        ResponseType: {id, name, description, links, publisher: {id, name},
        editions, first_year, last_year, numbered (any book has a series
        number), genres: [{abbr, name, works}] (distinct works, most
        first), authors: [{id, name, alt_name, editions}] (the 10 with the
        most books, most first)}; 400 for a bad id, 404 for an unknown one.
    """
    try:
        sid = _series_id(series_id)
    except BadParameter:
        return ResponseType('Virheellinen sarjan tunniste.',
                            HttpResponseCode.BAD_REQUEST.value)
    session = new_session()
    try:
        series = session.query(Pubseries).options(
            selectinload(Pubseries.links),
            selectinload(Pubseries.publisher)) \
            .filter(Pubseries.id == sid).first()
        if series is None:
            return _not_found()
        n, numbered, first, last = session.query(
            func.count(Edition.id), func.count(Edition.pubseriesnum),
            func.min(Edition.pubyear), func.max(Edition.pubyear)
        ).filter(Edition.pubseries_id == sid).one()
        works_n = func.count(func.distinct(Edition.work_id))
        genres = [{'abbr': g.abbr, 'name': g.name, 'works': g.n}
                  for g in session.query(Genre.abbr, Genre.name,
                                         works_n.label('n'))
                  .join(WorkGenre, WorkGenre.genre_id == Genre.id)
                  .join(Edition, Edition.work_id == WorkGenre.work_id)
                  .filter(Edition.pubseries_id == sid)
                  .group_by(Genre.abbr, Genre.name)
                  .order_by(works_n.desc(), Genre.name).all()]
        editions_n = func.count(func.distinct(Edition.id))
        authors = [{'id': a.id, 'name': a.name, 'alt_name': a.alt_name,
                    'editions': a.n}
                   for a in session.query(Person.id, Person.name,
                                          Person.alt_name,
                                          editions_n.label('n'))
                   .join(WorkContributor,
                         WorkContributor.person_id == Person.id)
                   .join(Edition, Edition.work_id == WorkContributor.work_id)
                   .filter(Edition.pubseries_id == sid,
                           WorkContributor.role_id == WRITER)
                   .group_by(Person.id, Person.name, Person.alt_name)
                   .order_by(editions_n.desc(), Person.name)
                   .limit(TOP_AUTHORS).all()]
        data = {
            'id': series.id, 'name': series.name.strip(),
            'description': series.description,
            'links': [{'link': li.link, 'description': li.description}
                      for li in series.links or []],
            'publisher': {'id': series.publisher.id,
                          'name': series.publisher.name}
            if series.publisher else None,
            'editions': n, 'first_year': first, 'last_year': last,
            'numbered': numbered > 0, 'genres': genres, 'authors': authors,
        }
    except SQLAlchemyError as exp:
        app.logger.error(f'pubseries_summary: {exp}')
        return ResponseType('pubseries_summary: Tietokantavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    finally:
        session.close()
    return ResponseType(data, HttpResponseCode.OK.value)


def _order(sort: str, numbered: bool) -> List[Any]:
    if sort == 'author':
        return [Work.author_str, Edition.pubyear, Edition.title, Edition.id]
    if sort == 'title':
        shown = func.coalesce(func.nullif(func.trim(Edition.title), ''),
                              Work.title)
        return [shown, Edition.pubyear, Edition.id]
    if sort == 'newest':
        return [Edition.pubyear.desc().nulls_last(), Edition.title,
                Edition.id]
    if sort == 'series' and numbered:
        # the series' own numbering; books without a number after them
        return [Edition.pubseriesnum.asc().nulls_last(),
                Edition.pubyear.asc().nulls_last(), Edition.title,
                Edition.id]
    # unnumbered: the order it came out in (pubseries.md)
    return [Edition.pubyear.asc().nulls_last(), Edition.title, Edition.id]


def pubseries_editions(series_id: str, params: Dict[str, str],
                       user_id: Optional[int] = None) -> ResponseType:
    """
    One page of a publisher series' editions, as the publisher page's.

    Args:
        series_id: the series.
        params: sort (series: by number when the books have one,
            otherwise by year; author, title, oldest, newest); page (from
            1); rows (50, 100 or 200; 100 by default); and the publisher
            page's filters q, year_min, year_max, genre, first.
        user_id: the logged-in user, for their owned and wishlisted marks.

    Returns:
        ResponseType: {total, page, rows, numbered, editions: [...], own};
        400 for a parameter that can't be used, 404 for an unknown series.
    """
    try:
        sid = _series_id(series_id)
        page = _int(params, 'page')
        page = 1 if page is None else page
        rows = _int(params, 'rows')
        rows = DEFAULT_ROWS if rows is None else rows
        sort = (params.get('sort') or 'series').strip()
        if page < 1 or rows not in ROWS or sort not in SORTS:
            raise BadParameter('page, rows or sort')
        session = new_session()
        try:
            if session.query(Pubseries.id).filter(
                    Pubseries.id == sid).first() is None:
                return _not_found()
            numbered = session.query(func.count(Edition.pubseriesnum)) \
                .filter(Edition.pubseries_id == sid).scalar() > 0
            query = _filtered(session, Edition.pubseries_id == sid, params)
            total = query.order_by(None).count()
            ids = [r[0] for r in query.order_by(*_order(sort, numbered))
                   .offset((page - 1) * rows).limit(rows).all()]
            editions = session.query(Edition).filter(Edition.id.in_(ids)) \
                .options(
                    selectinload(Edition.work).selectinload(Work.authors),
                    selectinload(Edition.work).selectinload(Work.genres),
                    selectinload(Edition.work).selectinload(Work.bookseries)
                    .selectinload(Bookseries.partof),
                    selectinload(Edition.pubseries),
                    selectinload(Edition.images),
                    selectinload(Edition.contributions)
                    .selectinload(EditionContributor.person),
            ).all() if ids else []
            owned, wished = _own_marks(session, user_id, ids)
            own = _own_counts(session, query, user_id)
            by_id = {e.id: e for e in editions}
            result = [_row(by_id[i], owned, wished) for i in ids
                      if i in by_id]
        finally:
            session.close()
    except BadParameter as exp:
        return ResponseType(f'pubseries_editions: virheellinen {exp}.',
                            HttpResponseCode.BAD_REQUEST.value)
    except SQLAlchemyError as exp:
        app.logger.error(f'pubseries_editions: {exp}')
        return ResponseType('pubseries_editions: Tietokantavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    return ResponseType({'total': total, 'page': page, 'rows': rows,
                         'numbered': numbered, 'editions': result,
                         'own': own}, HttpResponseCode.OK.value)
