"""
Tests for POST /api/searchworks in the book suggestions' modes: facets
(the options still available, and the number of matching works, for the
new suggestions page) and random suggestions.
"""

from sqlalchemy import text

from app.route_helpers import new_session

SF = 5


def _count(sql, **params):
    session = new_session()
    try:
        return session.execute(text(sql), params).scalar()
    finally:
        session.close()


def _post(api_client, body):
    response = api_client.post('/api/searchworks', data=body)
    response.assert_status(200)
    return response.data


class TestSuggestionFacets:
    """The facet answer counts the matching works."""

    def test_total_counts_every_work_without_filters(self, api_client):
        data = _post(api_client, {'facets': True})
        assert data['total'] == _count('SELECT count(*) FROM work')

    def test_total_follows_genre_and_decade(self, api_client):
        sf = _post(api_client, {'facets': True, 'genre': [SF]})
        assert sf['total'] == _count(
            'SELECT count(DISTINCT work_id) FROM workgenre '
            'WHERE genre_id = :g', g=SF)
        eighties = _post(api_client, {'facets': True, 'genre': [SF],
                                      'decades': [1980]})
        assert eighties['total'] == _count(
            'SELECT count(DISTINCT w.id) FROM work w '
            'JOIN workgenre wg ON wg.work_id = w.id '
            'WHERE wg.genre_id = :g AND w.pubyear BETWEEN 1980 AND 1989',
            g=SF)
        assert 0 < eighties['total'] < sf['total']
        assert eighties['decades'] == [1980]

    def test_tag_counts_fit_inside_the_total(self, api_client):
        data = _post(api_client, {'facets': True, 'genre': [SF]})
        assert data['tags']
        assert max(data['tags'].values()) <= data['total']


class TestRandomSuggestions:
    """Ten random works that fit, never the excluded ones."""

    def test_random_ten_fit_and_exclude(self, api_client):
        first = _post(api_client, {'random': True, 'count': 10,
                                   'genre': [SF]})
        assert len(first) == 10
        assert all(any(g['id'] == SF for g in w['genres']) for w in first)
        seen = [w['id'] for w in first]
        again = _post(api_client, {'random': True, 'count': 10,
                                   'genre': [SF], 'exclude': seen})
        assert not set(seen) & {w['id'] for w in again}
