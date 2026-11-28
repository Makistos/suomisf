"""
The people list (GET /api/peopleindex) for the new people list page.

Paged, filtered and sorted on the server with readable parameters, and with
each person's own counts per production role (people-list.md): books written,
short stories, translated books, edited books, covers and illustrated books.
"Esiintyy" (role 6) is never a role or a count.
"""

from typing import Any, Dict, List, Optional

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app import app
from app.impl import ResponseType
from app.route_helpers import new_session
from app.types import HttpResponseCode

ROWS = (20, 50, 100, 200)
DEFAULT_ROWS = 50
# Kirjoittaja, Kääntäjä, Toimittaja, Kansikuva, Kuvittaja
ROLES = (1, 2, 3, 4, 5)
COUNTS = ('works', 'stories', 'translations', 'edited', 'covers',
          'illustrations')
# Every sort puts empty values last in both directions (people-list.md).
SORTS = {
    'name': 'p.name {dir}, p.id',
    'born': 'p.dob {dir} NULLS LAST, p.name, p.id',
    'died': 'p.dod {dir} NULLS LAST, p.name, p.id',
    'nationality': 'cn.name {dir} NULLS LAST, p.name, p.id',
    'added': 'p.id {dir}',
    **{c: f'{c} {{dir}}, p.name, p.id' for c in COUNTS},
}

PEOPLE_SQL = """
WITH wc AS (
    SELECT person_id,
        count(DISTINCT work_id) FILTER (WHERE role_id = 1) AS works,
        count(DISTINCT work_id) FILTER (WHERE role_id = 3) AS edited
    FROM workcontributor GROUP BY person_id
), sc AS (
    SELECT person_id,
        count(DISTINCT shortstory_id) FILTER (WHERE role_id = 1) AS stories
    FROM storycontributor GROUP BY person_id
), ec AS (
    SELECT c.person_id,
        count(DISTINCT e.work_id) FILTER (WHERE c.role_id = 2)
            AS translations,
        count(DISTINCT c.edition_id) FILTER (WHERE c.role_id = 4) AS covers,
        count(DISTINCT e.work_id) FILTER (WHERE c.role_id = 5)
            AS illustrations
    FROM editioncontributor c JOIN edition e ON e.id = c.edition_id
    GROUP BY c.person_id
), rl AS (
    SELECT person_id, array_agg(DISTINCT role_id ORDER BY role_id) AS roles
    FROM (SELECT person_id, role_id FROM workcontributor
          UNION SELECT person_id, role_id FROM editioncontributor
          UNION SELECT person_id, role_id FROM storycontributor) x
    WHERE role_id IN (1, 2, 3, 4, 5)
    GROUP BY person_id
), people AS (
    SELECT p.id, p.name, p.alt_name, p.dob, p.dod, p.nationality_id,
        cn.name AS nationality_name,
        coalesce(wc.works, 0) AS works, coalesce(sc.stories, 0) AS stories,
        coalesce(ec.translations, 0) AS translations,
        coalesce(wc.edited, 0) AS edited, coalesce(ec.covers, 0) AS covers,
        coalesce(ec.illustrations, 0) AS illustrations,
        coalesce(rl.roles, '{{}}') AS roles
    FROM person p
    LEFT JOIN country cn ON cn.id = p.nationality_id
    LEFT JOIN wc ON wc.person_id = p.id
    LEFT JOIN sc ON sc.person_id = p.id
    LEFT JOIN ec ON ec.person_id = p.id
    LEFT JOIN rl ON rl.person_id = p.id
    WHERE {where}
)
SELECT p.*, count(*) OVER () AS total FROM people p
LEFT JOIN country cn ON cn.id = p.nationality_id
ORDER BY {order}
LIMIT :limit OFFSET :offset
"""


class BadParameter(ValueError):
    """A parameter that can't be used; reported as 400."""


def _int(params: Dict[str, str], name: str) -> Optional[int]:
    value = (params.get(name) or '').strip()
    if not value:
        return None
    if not value.isdigit():
        raise BadParameter(name)
    return int(value)


def _like(value: str) -> str:
    return value.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')


def people_index(params: Dict[str, str]) -> ResponseType:
    """
    One page of the people list.

    Args:
        params: q (from the start of a word of the name or the alternative
            name); initial (first letter of the name); role (1-5, people
            with that role in any book, edition or story); nationality
            (country id); born_min/born_max; unnamed (1 includes records
            without a name, for admins); sort (name, born, died,
            nationality, works, stories, translations, edited, covers,
            illustrations); dir (asc, desc); page (from 1); rows (50, 100,
            200).

    Returns:
        ResponseType: {total, page, rows, people: [{id, name, alt_name,
        dob, dod, nationality: {id, name} | null, counts: {works, stories,
        translations, edited, covers, illustrations}, roles: [role ids]}]};
        400 for a parameter that can't be used.
    """
    try:
        page = _int(params, 'page') or 0
        page = 1 if params.get('page') in (None, '') else page
        rows = _int(params, 'rows') or DEFAULT_ROWS
        sort = (params.get('sort') or 'name').strip()
        direction = (params.get('dir') or '').strip() or \
            ('desc' if sort in COUNTS or sort == 'added' else 'asc')
        if page < 1 or rows not in ROWS or sort not in SORTS or \
                direction not in ('asc', 'desc'):
            raise BadParameter('page, rows, sort or dir')
        where: List[str] = []
        args: Dict[str, Any] = {'limit': rows, 'offset': (page - 1) * rows}
        if params.get('unnamed') != '1':
            where.append("coalesce(trim(p.name), '') <> ''")
        q = (params.get('q') or '').strip()
        if q:
            where.append(
                "(p.name ILIKE :q_start OR p.alt_name ILIKE :q_start OR "
                "p.name ILIKE :q_word OR p.alt_name ILIKE :q_word OR "
                "p.name ILIKE :q_dash OR p.alt_name ILIKE :q_dash)")
            args.update(q_start=f'{_like(q)}%', q_word=f'% {_like(q)}%',
                        q_dash=f'%-{_like(q)}%')
        initial = (params.get('initial') or '').strip()
        if initial:
            if len(initial) != 1 or not initial.isalpha():
                raise BadParameter('initial')
            where.append('upper(left(p.name, 1)) = :initial')
            args['initial'] = initial.upper()
        role = _int(params, 'role')
        if role is not None:
            if role not in ROLES:
                raise BadParameter('role')
            where.append(':role = ANY(rl.roles)')
            args['role'] = role
        nationality = _int(params, 'nationality')
        if nationality is not None:
            where.append('p.nationality_id = :nationality')
            args['nationality'] = nationality
        born_min = _int(params, 'born_min')
        born_max = _int(params, 'born_max')
        if born_min is not None:
            where.append('p.dob >= :born_min')
            args['born_min'] = born_min
        if born_max is not None:
            where.append('p.dob <= :born_max')
            args['born_max'] = born_max
        sql = PEOPLE_SQL.format(
            where=' AND '.join(where) or 'TRUE',
            order=SORTS[sort].format(dir=direction.upper()))
        session = new_session()
        try:
            result = session.execute(text(sql), args).all()
            if not result and page > 1:
                # past the last page: the total still comes from page one
                args['offset'] = 0
                first = session.execute(text(sql), args).first()
                total = first.total if first else 0
            else:
                total = result[0].total if result else 0
        finally:
            session.close()
    except BadParameter as exp:
        app.logger.info(f'people_index: bad parameter {exp}.')
        return ResponseType(f'Virheellinen parametri: {exp}',
                            HttpResponseCode.BAD_REQUEST.value)
    except SQLAlchemyError as exp:
        app.logger.error(f'people_index: {exp}')
        return ResponseType('people_index: Tietokantavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    return ResponseType({
        'total': total, 'page': page, 'rows': rows,
        'people': [{
            'id': r.id, 'name': r.name, 'alt_name': r.alt_name,
            'dob': r.dob, 'dod': r.dod,
            'nationality': ({'id': r.nationality_id,
                             'name': r.nationality_name}
                            if r.nationality_id else None),
            'counts': {c: getattr(r, c) for c in COUNTS},
            'roles': list(r.roles),
        } for r in result],
    }, HttpResponseCode.OK.value)
