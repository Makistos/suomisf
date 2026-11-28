"""
SuomiSF API: a user's books one page at a time (GET /api/users/<id>/books).

The new profile page (docs/ui-redesign/pages/users-admin.md in the frontend)
pages the collection, wishlist and read list on the server instead of
loading them whole (986 rows, 326 kB). The current endpoints stay. Expected
values come from SQL on the test database; a test user's rows are added and
removed by the tests that need them.
"""

import pytest
from sqlalchemy import text

from app.route_helpers import new_session

WISHLIST = 6


def _rows(sql, **params):
    session = new_session()
    try:
        return session.execute(text(sql), params).all()
    finally:
        session.close()


def _exec(sql, **params):
    session = new_session()
    try:
        session.execute(text(sql), params)
        session.commit()
    finally:
        session.close()


def _get(client, uid, query=''):
    response = client.get(f'/api/users/{uid}/books{query}')
    response.assert_status(200)
    return response.data


@pytest.fixture
def collector():
    """A user with owned, wishlisted and read books (rows added here)."""
    uid = _rows("SELECT id FROM suomisf.user ORDER BY id LIMIT 1")[0][0]
    editions = [r[0] for r in _rows(
        'SELECT e.id FROM suomisf.edition e WHERE NOT EXISTS (SELECT 1 FROM '
        'suomisf.userbook u WHERE u.edition_id = e.id AND u.user_id = :u) '
        'ORDER BY e.id LIMIT 60', u=uid)]
    works = [r[0] for r in _rows(
        'SELECT w.id FROM suomisf.work w WHERE NOT EXISTS (SELECT 1 FROM '
        'suomisf.userwork u WHERE u.work_id = w.id AND u.user_id = :u) '
        'ORDER BY w.id LIMIT 3', u=uid)]
    for i, e in enumerate(editions[:55]):
        _exec('INSERT INTO suomisf.userbook (edition_id, user_id, '
              'condition_id, description) VALUES (:e, :u, :c, :d)',
              e=e, u=uid, c=(i % 5) + 1, d='testnote' if i == 0 else None)
    for e in editions[55:]:
        _exec('INSERT INTO suomisf.userbook (edition_id, user_id, '
              'condition_id) VALUES (:e, :u, 6)', e=e, u=uid)
    for w, opinion in zip(works, (1, 0, None)):
        _exec('INSERT INTO suomisf.userwork (user_id, work_id, opinion) '
              'VALUES (:u, :w, :o)', u=uid, w=w, o=opinion)
    yield uid, editions, works
    _exec('DELETE FROM suomisf.userbook WHERE user_id = :u AND '
          'edition_id = ANY(:e)', u=uid, e=editions)
    _exec('DELETE FROM suomisf.userwork WHERE user_id = :u AND '
          'work_id = ANY(:w)', u=uid, w=works)


def _counts(uid):
    return {
        'owned': _rows('SELECT count(*) FROM suomisf.userbook WHERE user_id '
                       '= :u AND condition_id BETWEEN 1 AND 5', u=uid)[0][0],
        'wishlist': _rows('SELECT count(*) FROM suomisf.userbook WHERE '
                          'user_id = :u AND condition_id = 6', u=uid)[0][0],
        'read': _rows('SELECT count(*) FROM suomisf.userwork WHERE '
                      'user_id = :u', u=uid)[0][0],
    }


class TestUserBooks:
    """The three lists, paging, search, filters and sorts."""

    def test_owned_paged_with_counts(self, api_client, collector):
        uid, _, _ = collector
        counts = _counts(uid)
        data = _get(api_client, uid)
        assert data['counts'] == counts
        assert data['total'] == counts['owned'] >= 55
        assert (data['page'], data['rows'], len(data['books'])) == (1, 25, 25)
        second = _get(api_client, uid, '?page=2')['books']
        assert {b['edition_id'] for b in second}.isdisjoint(
            {b['edition_id'] for b in data['books']})
        assert len(_get(api_client, uid, '?rows=50')['books']) == 50
        book = data['books'][0]
        assert {'edition_id', 'work_id', 'title', 'author_str', 'pubyear',
                'version', 'editionnum', 'publisher_id', 'publisher_name',
                'condition_name', 'value', 'description', 'best_price',
                'match_quality', 'has_linked_products'} <= set(book)

    def test_wishlist(self, api_client, collector):
        uid, editions, _ = collector
        data = _get(api_client, uid, '?list=wishlist&rows=50')
        assert data['total'] == _counts(uid)['wishlist']
        assert {e for e in editions[55:]} <= {b['edition_id']
                                             for b in data['books']}

    def test_read_list_with_opinions(self, api_client, collector):
        uid, _, works = collector
        data = _get(api_client, uid, '?list=read&rows=50')
        assert data['total'] == _counts(uid)['read']
        mine = {b['work_id']: b['opinion'] for b in data['books']}
        assert [mine[w] for w in works] == [1, 0, None]
        liked = _get(api_client, uid, '?list=read&opinion=1&rows=50')
        assert all(b['opinion'] == 1 for b in liked['books'])
        none = _get(api_client, uid, '?list=read&opinion=none&rows=50')
        assert all(b['opinion'] is None for b in none['books'])

    def test_search_and_condition(self, api_client, collector):
        uid, _, _ = collector
        found = _get(api_client, uid, '?q=testnote')
        assert [b['description'] for b in found['books']] == ['testnote']
        k3 = _get(api_client, uid, '?condition=3&rows=50')
        assert k3['total'] == _rows(
            'SELECT count(*) FROM suomisf.userbook WHERE user_id = :u AND '
            'condition_id = 3', u=uid)[0][0]
        assert all(b['condition_name'] == 'K3' for b in k3['books'])

    def test_sorts(self, api_client, collector):
        uid, _, _ = collector
        years = [b['pubyear'] for b in _get(api_client, uid, '?sort=year')
                 ['books']]
        assert years == sorted(years)
        newest = [b['pubyear'] for b in _get(api_client, uid,
                                             '?sort=newest')['books']]
        assert newest == sorted(newest, reverse=True)
        best = [b['value'] for b in _get(api_client, uid,
                                         '?sort=condition')['books']]
        assert best == sorted(best, reverse=True)
        assert _get(api_client, uid, '?sort=title')['total'] > 0

    def test_bad_parameters_and_unknown_user(self, api_client):
        for query in ('?list=x', '?rows=7', '?page=0', '?sort=x',
                      '?condition=x', '?opinion=x'):
            assert api_client.get(f'/api/users/2/books{query}') \
                .status_code == 400, query
        assert api_client.get('/api/users/99999999/books').status_code \
            == 404
        assert api_client.get('/api/users/x/books').status_code == 400
