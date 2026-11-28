"""
A user's books one page at a time (GET /api/users/<id>/books) for the new
profile page: the collection, the wishlist and the read list, with search,
sort and filters. GET /api/editions/owned/<id>, /api/editions/wishlist/<id>
and /api/works/read/<id> keep returning whole lists for the current page.
"""

from typing import Any, Dict, List

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app import app
from app.impl import ResponseType
from app.impl_bookindex import BadParameter, _int, _ints
from app.route_helpers import new_session
from app.types import HttpResponseCode

LISTS = ('owned', 'wishlist', 'read')
ROWS = (25, 50)
WISHLIST = 6
OPINIONS = {'1': 1, '0': 0, '-1': -1}

BOOK_SORTS = {
    'author': 'w.author_str, e.title, e.pubyear, e.id',
    'title': 'e.title, e.pubyear, e.id',
    'year': 'e.pubyear ASC NULLS LAST, w.author_str, e.title, e.id',
    'newest': 'e.pubyear DESC NULLS LAST, w.author_str, e.title, e.id',
    'condition': 'c.value DESC, w.author_str, e.title, e.id',
}
READ_SORTS = {
    'author': 'w.author_str, w.title, w.id',
    'title': 'w.title, w.id',
    'year': 'w.pubyear ASC NULLS LAST, w.title, w.id',
    'newest': 'w.pubyear DESC NULLS LAST, w.title, w.id',
}

BOOKS_SQL = """
SELECT ub.description, e.id AS edition_id, e.title, e.version, e.editionnum,
    e.pubyear, c.value, w.author_str, e.publisher_id,
    p.name AS publisher_name, w.id AS work_id, c.name AS condition_name,
    count(*) OVER () AS total
FROM userbook ub
JOIN edition e ON e.id = ub.edition_id
JOIN bookcondition c ON c.id = ub.condition_id
JOIN work w ON w.id = e.work_id
LEFT JOIN publisher p ON p.id = e.publisher_id
WHERE {where}
ORDER BY {order}
LIMIT :limit OFFSET :offset
"""

READ_SQL = """
SELECT w.id AS work_id, uw.opinion, uw.description, w.title, w.author_str,
    w.pubyear, count(*) OVER () AS total
FROM userwork uw
JOIN work w ON w.id = uw.work_id
WHERE {where}
ORDER BY {order}
LIMIT :limit OFFSET :offset
"""

COUNTS_SQL = """
SELECT
    (SELECT count(*) FROM userbook WHERE user_id = :uid
        AND condition_id BETWEEN 1 AND 5) AS owned,
    (SELECT count(*) FROM userbook WHERE user_id = :uid
        AND condition_id = 6) AS wishlist,
    (SELECT count(*) FROM userwork WHERE user_id = :uid) AS read
"""


def user_books(user_id: str, params: Dict[str, str]) -> ResponseType:
    """
    One page of a user's collection, wishlist or read list.

    Args:
        user_id: the user.
        params: list (owned, wishlist, read; owned by default); q (part of
            the title, author, publisher or the user's note); condition
            (comma-separated condition ids 1-5, owned only); opinion (1, 0,
            -1 or none, read only); sort (author, title, year, newest;
            condition for owned); page (from 1); rows (25 or 50; 25 by
            default).

    Returns:
        ResponseType: {total, page, rows, list, counts: {owned, wishlist,
        read}, books: [...]}: owned and wishlist rows as GET
        /api/editions/owned/<id> gives them (with prices), read rows as GET
        /api/works/read/<id>; 400 for a parameter that can't be used, 404
        for an unknown user.
    """
    if not str(user_id).isdigit():
        return ResponseType('Virheellinen käyttäjätunnus.',
                            HttpResponseCode.BAD_REQUEST.value)
    uid = int(user_id)
    try:
        kind = (params.get('list') or 'owned').strip()
        page = _int(params, 'page')
        page = 1 if page is None else page
        rows = _int(params, 'rows')
        rows = ROWS[0] if rows is None else rows
        sort = (params.get('sort') or 'author').strip()
        sorts = READ_SORTS if kind == 'read' else BOOK_SORTS
        if kind not in LISTS or page < 1 or rows not in ROWS or \
                sort not in sorts:
            raise BadParameter('list, page, rows or sort')
        opinion = (params.get('opinion') or '').strip()
        if opinion and opinion != 'none' and opinion not in OPINIONS:
            raise BadParameter('opinion')
        args: Dict[str, Any] = {'uid': uid, 'limit': rows,
                                'offset': (page - 1) * rows}
        q = (params.get('q') or '').strip()
        if kind == 'read':
            where: List[str] = ['uw.user_id = :uid']
            if q:
                where.append("(w.title ILIKE :q OR w.author_str ILIKE :q OR "
                             "uw.description ILIKE :q)")
            if opinion == 'none':
                where.append('uw.opinion IS NULL')
            elif opinion:
                where.append('uw.opinion = :opinion')
                args['opinion'] = OPINIONS[opinion]
            sql = READ_SQL.format(where=' AND '.join(where),
                                  order=READ_SORTS[sort])
        else:
            where = ['ub.user_id = :uid',
                     'ub.condition_id = 6' if kind == 'wishlist'
                     else 'ub.condition_id BETWEEN 1 AND 5']
            if q:
                where.append("(e.title ILIKE :q OR w.author_str ILIKE :q OR "
                             "p.name ILIKE :q OR ub.description ILIKE :q)")
            conditions = _ints(params, 'condition')
            if conditions:
                if any(c < 1 or c > 5 for c in conditions):
                    raise BadParameter('condition')
                where.append('ub.condition_id = ANY(:conditions)')
                args['conditions'] = conditions
            sql = BOOKS_SQL.format(where=' AND '.join(where),
                                   order=BOOK_SORTS[sort])
        if q:
            args['q'] = f'%{q}%'
        session = new_session()
        try:
            if session.execute(text('SELECT 1 FROM "user" WHERE id = :uid'),
                               {'uid': uid}).first() is None:
                return ResponseType('Käyttäjää ei löydy.',
                                    HttpResponseCode.NOT_FOUND.value)
            counts = dict(session.execute(text(COUNTS_SQL),
                                          {'uid': uid}).one()._mapping)
            result = session.execute(text(sql), args).all()
            total = result[0].total if result else 0
            if not result and page > 1:
                args['offset'] = 0
                head = session.execute(text(sql), args).first()
                total = head.total if head else 0
            books = [{k: v for k, v in r._mapping.items() if k != 'total'}
                     for r in result]
            if kind != 'read' and books:
                # prices for this page only (the whole collection took the
                # current page's endpoint most of its time)
                from app.impl_editions import _attach_best_prices
                for b in books:
                    b.update(best_price=None, match_quality=None,
                             has_linked_products=False)
                _attach_best_prices(session, books, kind == 'wishlist')
        finally:
            session.close()
    except BadParameter as exp:
        return ResponseType(f'Virheellinen parametri: {exp}',
                            HttpResponseCode.BAD_REQUEST.value)
    except SQLAlchemyError as exp:
        app.logger.error(f'user_books: {exp}')
        return ResponseType('user_books: Tietokantavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    return ResponseType({'total': total, 'page': page, 'rows': rows,
                         'list': kind, 'counts': counts, 'books': books},
                        HttpResponseCode.OK.value)
