"""
The paged short story index (GET /api/shortindex) for the new short story
index page.

Every story, filtered, sorted and paged on the server, with what a row shows.
POST /api/searchshorts keeps serving the current page.
"""

from typing import Any, Dict, List, Optional, Set

from sqlalchemy import func, or_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import selectinload

from app import app
from app.impl import ResponseType
from app.impl_bookindex import BadParameter, _int, _ints, _text_match
from app.orm_decl import (Awarded, Edition, Issue, IssueContent, Person,
                          ShortStory, StoryContributor)
from app.route_helpers import new_session
from app.types import HttpResponseCode

ROWS = (20, 25, 50)
SORTS = ('title', 'author', 'year', 'newest', 'added')
# Kirjoittaja, Kääntäjä, Esiintyy (short-index.md)
ROLES = (1, 2, 6)
WRITER = 1


def _person_ids(session: Any, text: str) -> Any:
    """People whose name or alternative name starts with the text, or has a
    word that does."""
    return session.query(Person.id).filter(or_(
        _text_match(Person.name, text), _text_match(Person.alt_name, text)))


def _filtered(session: Any, params: Dict[str, str]) -> Any:
    query = session.query(ShortStory.id)
    person = (params.get('person') or '').strip()
    role = _int(params, 'role')
    if role is not None and role not in ROLES:
        raise BadParameter('role')
    if person:
        people = _person_ids(session, person)
        contributed = session.query(StoryContributor.shortstory_id).filter(
            or_(StoryContributor.person_id.in_(people),
                StoryContributor.real_person_id.in_(people)))
        if role is not None:
            contributed = contributed.filter(StoryContributor.role_id == role)
        query = query.filter(ShortStory.id.in_(contributed))
    title = (params.get('title') or '').strip()
    if title:
        query = query.filter(_text_match(ShortStory.title, title))
    orig_title = (params.get('orig_title') or '').strip()
    if orig_title:
        query = query.filter(_text_match(ShortStory.orig_title, orig_title))
    year_min = _int(params, 'year_min')
    year_max = _int(params, 'year_max')
    if year_min is not None:
        query = query.filter(ShortStory.pubyear >= year_min)
    if year_max is not None:
        query = query.filter(ShortStory.pubyear <= year_max)
    types = _ints(params, 'type')
    if types:
        query = query.filter(ShortStory.story_type.in_(types))
    magazine = _int(params, 'magazine')
    if magazine is not None:
        in_magazine = session.query(IssueContent.shortstory_id).join(
            Issue, Issue.id == IssueContent.issue_id).filter(
            Issue.magazine_id == magazine)
        query = query.filter(ShortStory.id.in_(in_magazine))
    nationality = _int(params, 'nationality')
    if nationality is not None:
        # As in the book index: the credited writer's country.
        from_country = session.query(StoryContributor.shortstory_id).join(
            Person, Person.id == StoryContributor.person_id).filter(
            StoryContributor.role_id == WRITER,
            Person.nationality_id == nationality)
        query = query.filter(ShortStory.id.in_(from_country))
    if params.get('awarded') == '1':
        query = query.filter(ShortStory.id.in_(
            session.query(Awarded.story_id).filter(
                Awarded.story_id.isnot(None))))
    return query


def _order(session: Any, sort: str) -> List[Any]:
    if sort == 'added':
        return [ShortStory.id.desc()]
    if sort == 'author':
        first_writer = session.query(func.min(Person.name)).join(
            StoryContributor, StoryContributor.person_id == Person.id
        ).filter(StoryContributor.shortstory_id == ShortStory.id,
                 StoryContributor.role_id == WRITER) \
            .correlate(ShortStory).scalar_subquery()
        return [first_writer.asc().nulls_last(), ShortStory.title,
                ShortStory.id]
    if sort == 'year':
        return [ShortStory.pubyear.asc().nulls_last(), ShortStory.title,
                ShortStory.id]
    if sort == 'newest':
        return [ShortStory.pubyear.desc().nulls_last(), ShortStory.title,
                ShortStory.id]
    return [ShortStory.title, ShortStory.id]


def _person(p: Optional[Person]) -> Optional[Dict[str, Any]]:
    return {'id': p.id, 'name': p.name, 'alt_name': p.alt_name} if p \
        else None


def _row(s: ShortStory, awarded: Set[int],
         matched: Dict[int, Set[int]]) -> Dict[str, Any]:
    return {
        'id': s.id, 'title': s.title, 'orig_title': s.orig_title,
        'pubyear': s.pubyear,
        'lang': {'id': s.lang.id} if s.lang else None,
        'type': {'id': s.type.id, 'name': s.type.name} if s.type else None,
        'genres': [{'abbr': g.abbr, 'name': g.name} for g in s.genres or []],
        'contributors': [{
            'person': _person(c.person), 'real_person': _person(c.real_person),
            'role': {'id': c.role_id}, 'description': c.description,
        } for c in s.contributors or [] if c.person],
        'editions': [{
            'id': e.id, 'pubyear': e.pubyear,
            'work': ({'id': e.work.id, 'title': e.work.title,
                      'pubyear': e.work.pubyear} if e.work else None),
        } for e in s.editions or []],
        'issues': [{
            'id': i.id, 'cover_number': i.cover_number, 'year': i.year,
            'magazine': ({'id': i.magazine.id, 'name': i.magazine.name}
                         if i.magazine else None),
        } for i in s.issues or []],
        'awarded': s.id in awarded,
        # the searched person's roles in it ("muu rooli", short-index.md)
        'matched_roles': sorted(matched.get(s.id, set())),
    }


def short_index(params: Dict[str, str]) -> ResponseType:
    """
    One page of the short story index.

    Args:
        params: person (from the start of a word of a contributor's name
            or alternative name, any role by default); role (1 Kirjoittaja,
            2 Kääntäjä, 6 Esiintyy: narrows the person); title, orig_title
            (from the start of a word); year_min, year_max (the story's
            year); magazine (a magazine id); type (comma-separated story
            type ids); nationality (writer's country id); awarded=1; sort
            (title, author, year, newest); page (from 1); rows (25 or 50;
            50 by default).

    Returns:
        ResponseType: {total, page, rows, shorts: [{id, title, orig_title,
        pubyear, lang, type, genres, contributors, editions, issues,
        awarded, matched_roles}]}; 400 for a parameter that can't be used.
    """
    try:
        page = _int(params, 'page')
        page = 1 if page is None else page
        rows = _int(params, 'rows')
        rows = ROWS[-1] if rows is None else rows
        sort = (params.get('sort') or 'title').strip()
        if page < 1 or rows not in ROWS or sort not in SORTS:
            raise BadParameter('page, rows or sort')
        session = new_session()
        try:
            query = _filtered(session, params)
            total = query.order_by(None).count()
            ids = [r[0] for r in query.order_by(*_order(session, sort))
                   .offset((page - 1) * rows).limit(rows).all()]
            shorts = session.query(ShortStory).filter(
                ShortStory.id.in_(ids)).options(
                selectinload(ShortStory.type), selectinload(ShortStory.lang),
                selectinload(ShortStory.genres),
                selectinload(ShortStory.contributors)
                .selectinload(StoryContributor.person),
                selectinload(ShortStory.contributors)
                .selectinload(StoryContributor.real_person),
                selectinload(ShortStory.editions).selectinload(Edition.work),
                selectinload(ShortStory.issues).selectinload(Issue.magazine),
            ).all() if ids else []
            awarded = {r[0] for r in session.query(Awarded.story_id).filter(
                Awarded.story_id.in_(ids)).all()} if ids else set()
            matched: Dict[int, Set[int]] = {}
            person = (params.get('person') or '').strip()
            if person and ids:
                people = _person_ids(session, person)
                for sid, role in session.query(
                        StoryContributor.shortstory_id,
                        StoryContributor.role_id).filter(
                        StoryContributor.shortstory_id.in_(ids),
                        or_(StoryContributor.person_id.in_(people),
                            StoryContributor.real_person_id.in_(people))):
                    matched.setdefault(sid, set()).add(role)
            by_id = {s.id: s for s in shorts}
            result = [_row(by_id[i], awarded, matched) for i in ids
                      if i in by_id]
        finally:
            session.close()
    except BadParameter as exp:
        app.logger.info(f'short_index: bad parameter {exp}.')
        return ResponseType(f'Virheellinen parametri: {exp}',
                            HttpResponseCode.BAD_REQUEST.value)
    except SQLAlchemyError as exp:
        app.logger.error(f'short_index: {exp}')
        return ResponseType('short_index: Tietokantavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    return ResponseType({'total': total, 'page': page, 'rows': rows,
                         'shorts': result}, HttpResponseCode.OK.value)
