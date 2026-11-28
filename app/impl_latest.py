"""
The newest printings for the new latest additions page
(GET /api/latesteditions), in the publisher page's edition rows.
GET /api/latest/<type>/<count> keeps serving the current page.
"""

from typing import Dict, Optional

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import selectinload

from app import app
from app.impl import ResponseType
from app.impl_bookindex import BadParameter, _int, _own_marks
from app.impl_publisherpage import _row
from app.orm_decl import Bookseries, Edition, EditionContributor, Work
from app.route_helpers import new_session
from app.types import HttpResponseCode

ROWS = (20, 50)


def latest_editions(params: Dict[str, str],
                    user_id: Optional[int] = None) -> ResponseType:
    """
    The newest printings first, one page at a time.

    Args:
        params: page (from 1), rows (20 or 50; 20 by default).
        user_id: the logged-in user, for their owned and wishlisted marks.

    Returns:
        ResponseType: {total, page, rows, editions: [...]} in the rows of
        GET /api/publishers/<id>/editions; 400 for a bad page or rows.
    """
    try:
        page = _int(params, 'page')
        page = 1 if page is None else page
        rows = _int(params, 'rows')
        rows = ROWS[0] if rows is None else rows
        if page < 1 or rows not in ROWS:
            raise BadParameter('page or rows')
        session = new_session()
        try:
            total = session.query(Edition.id).count()
            ids = [r[0] for r in session.query(Edition.id)
                   .order_by(Edition.id.desc())
                   .offset((page - 1) * rows).limit(rows).all()]
            editions = session.query(Edition).filter(Edition.id.in_(ids)) \
                .options(
                    selectinload(Edition.work).selectinload(Work.authors),
                    selectinload(Edition.work).selectinload(Work.genres),
                    selectinload(Edition.work).selectinload(Work.bookseries)
                    .selectinload(Bookseries.partof),
                    selectinload(Edition.pubseries),
                    selectinload(Edition.publisher),
                    selectinload(Edition.images),
                    selectinload(Edition.contributions)
                    .selectinload(EditionContributor.person),
            ).all() if ids else []
            owned, wished = _own_marks(session, user_id, ids)
            by_id = {e.id: e for e in editions}
            result = []
            for i in ids:
                if i in by_id:
                    row = _row(by_id[i], owned, wished)
                    e = by_id[i]
                    # the list mixes publishers, so each row names its own
                    row['publisher'] = ({'id': e.publisher.id,
                                         'name': e.publisher.name}
                                        if e.publisher else None)
                    result.append(row)
        finally:
            session.close()
    except BadParameter as exp:
        return ResponseType(f'Virheellinen parametri: {exp}',
                            HttpResponseCode.BAD_REQUEST.value)
    except SQLAlchemyError as exp:
        app.logger.error(f'latest_editions: {exp}')
        return ResponseType('latest_editions: Tietokantavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    return ResponseType({'total': total, 'page': page, 'rows': rows,
                         'editions': result}, HttpResponseCode.OK.value)
