"""
SuomiSF API: the new publisher series pages.

GET /api/pubseriesindex is the light list (no editions); GET
/api/pubseries/<id>/summary and /editions serve the new series page with
the publisher page's edition rows. Expected values come from SQL.
"""

from sqlalchemy import text

from app.route_helpers import new_session

SCIFI = 180  # WSOY's Sci-fi -sarja: 55 books, unnumbered


def _rows(sql, **params):
    session = new_session()
    try:
        return session.execute(text(sql), params).all()
    finally:
        session.close()


def _numbered():
    """The series with the most numbered books."""
    return _rows('SELECT pubseries_id FROM suomisf.edition WHERE '
                 'pubseriesnum IS NOT NULL AND pubseries_id IS NOT NULL '
                 'GROUP BY pubseries_id ORDER BY count(*) DESC LIMIT 1')[0][0]


def _get(client, path):
    response = client.get(path)
    response.assert_status(200)
    return response.data


class TestPubseriesIndex:
    """GET /api/pubseriesindex."""

    def test_every_series_with_counts_and_trimmed_names(self, api_client):
        data = _get(api_client, '/api/pubseriesindex')
        expected = {r.id: r for r in _rows(
            'SELECT s.id, s.publisher_id, count(e.id) AS n, '
            'min(e.pubyear) AS first, max(e.pubyear) AS last FROM '
            'suomisf.pubseries s LEFT JOIN suomisf.edition e ON '
            'e.pubseries_id = s.id GROUP BY s.id')}
        assert len(data) == len(expected)
        for s in data:
            row = expected[s['id']]
            assert (s['editions'], s['first_year'], s['last_year']) == \
                (row.n, row.first, row.last)
            assert s['publisher']['id'] == row.publisher_id
            assert s['name'] == s['name'].strip()
            assert 'editions_list' not in s
        scifi = next(s for s in data if s['id'] == SCIFI)
        assert scifi['publisher']['name'] == 'WSOY'
        assert scifi['editions'] == 55


class TestPubseriesSummary:
    """GET /api/pubseries/<id>/summary."""

    def test_facts_genres_and_authors(self, api_client):
        data = _get(api_client, f'/api/pubseries/{SCIFI}/summary')
        n, first, last = _rows(
            'SELECT count(*), min(pubyear), max(pubyear) FROM '
            'suomisf.edition WHERE pubseries_id = :s', s=SCIFI)[0]
        assert data['name'] == 'Sci-fi -sarja'
        assert data['publisher']['name'] == 'WSOY'
        assert (data['editions'], data['first_year'], data['last_year']) == \
            (n, first, last)
        assert data['numbered'] is False
        sf = next(g for g in data['genres'] if g['abbr'] == 'SF')
        assert sf['works'] == _rows(
            'SELECT count(DISTINCT e.work_id) FROM suomisf.edition e JOIN '
            'suomisf.workgenre wg ON wg.work_id = e.work_id JOIN '
            "suomisf.genre g ON g.id = wg.genre_id WHERE g.abbr = 'SF' "
            'AND e.pubseries_id = :s', s=SCIFI)[0][0]
        top = data['authors'][0]
        assert top['editions'] == _rows(
            'SELECT count(DISTINCT e.id) FROM suomisf.edition e JOIN '
            'suomisf.workcontributor wc ON wc.work_id = e.work_id WHERE '
            'wc.role_id = 1 AND wc.person_id = :p AND e.pubseries_id = :s',
            p=top['id'], s=SCIFI)[0][0]
        counts = [a['editions'] for a in data['authors']]
        assert counts == sorted(counts, reverse=True)
        assert len(data['authors']) <= 10
        assert 'links' in data and 'description' in data

    def test_numbered_series(self, api_client):
        assert _get(api_client, f'/api/pubseries/{_numbered()}/summary')[
            'numbered'] is True

    def test_unknown_and_bad_ids(self, api_client):
        assert api_client.get('/api/pubseries/99999999/summary') \
            .status_code == 404
        assert api_client.get('/api/pubseries/x/summary').status_code == 400


class TestPubseriesEditions:
    """GET /api/pubseries/<id>/editions."""

    def test_unnumbered_series_in_publication_order(self, api_client):
        data = _get(api_client, f'/api/pubseries/{SCIFI}/editions')
        assert data['total'] == 55
        years = [e['pubyear'] for e in data['editions']]
        assert years == sorted(years)
        assert all(e['pubseries']['id'] == SCIFI for e in data['editions'])
        assert 'own' in data

    def test_numbered_series_in_number_order(self, api_client):
        sid = _numbered()
        nums = [e['pubseriesnum'] for e in _get(
            api_client, f'/api/pubseries/{sid}/editions?rows=200')
            ['editions']]
        known = [x for x in nums if x is not None]
        assert known == sorted(known)
        # books without a number come after the numbered ones
        assert nums[:len(known)] == known

    def test_author_and_title_sorts_and_paging(self, api_client):
        ids = [e['id'] for e in _get(
            api_client, f'/api/pubseries/{SCIFI}/editions?sort=author')
            ['editions']]
        assert ids == [r[0] for r in _rows(
            'SELECT e.id FROM suomisf.edition e JOIN suomisf.work w ON '
            'w.id = e.work_id WHERE e.pubseries_id = :s ORDER BY '
            'w.author_str, e.pubyear, e.title, e.id', s=SCIFI)]
        first = _get(api_client,
                     f'/api/pubseries/{SCIFI}/editions?rows=50')['editions']
        second = _get(api_client, f'/api/pubseries/{SCIFI}/editions'
                      '?rows=50&page=2')['editions']
        assert len(first) == 50 and len(second) == 5
        assert _get(api_client, f'/api/pubseries/{SCIFI}/editions'
                    '?sort=title')['total'] == 55

    def test_bad_parameters_and_unknown_series(self, api_client):
        for query in ('?sort=x', '?rows=7', '?page=0'):
            assert api_client.get(f'/api/pubseries/{SCIFI}/editions{query}') \
                .status_code == 400, query
        assert api_client.get('/api/pubseries/99999999/editions') \
            .status_code == 404
