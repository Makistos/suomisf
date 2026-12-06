"""
SuomiSF API: the new book series pages.

GET /api/bookseriesindex is the light list (no works); GET
/api/bookseries/<id>/summary has the series' facts and subseries; the books
come from GET /api/bookindex?bookseries=<id> with the series' own orders.
Expected values come from SQL.
"""

from sqlalchemy import text

from app.route_helpers import new_session

DISCWORLD = 488  # Kiekkomaailma: 34 books, Mort (4) and Noitasiskokset (6)
WARRIORS = 374   # Soturikissat: 10 subseries


def _rows(sql, **params):
    session = new_session()
    try:
        return session.execute(text(sql), params).all()
    finally:
        session.close()


def _get(client, path):
    response = client.get(path)
    response.assert_status(200)
    return response.data


class TestBookseriesIndex:
    """GET /api/bookseriesindex."""

    def test_every_series_with_counts_years_parent_and_authors(
            self, api_client):
        data = _get(api_client, '/api/bookseriesindex')
        expected = {r.id: r for r in _rows(
            'SELECT s.id, s.parent_id, count(w.id) AS n, '
            'min(w.pubyear) AS first, max(w.pubyear) AS last FROM '
            'suomisf.bookseries s LEFT JOIN suomisf.work w ON '
            'w.bookseries_id = s.id GROUP BY s.id')}
        assert len(data) == len(expected)
        for s in data:
            row = expected[s['id']]
            assert (s['works'], s['first_year'], s['last_year']) == \
                (row.n, row.first, row.last)
            assert (s['partof'] or {}).get('id') == row.parent_id
            assert s['name'] == s['name'].strip()
        disc = next(s for s in data if s['id'] == DISCWORLD)
        assert disc['works'] == 34
        assert 'Terry Pratchett' in [a['alt_name'] for a in disc['authors']]
        sub = next(s for s in data if s['partof'] and
                   s['partof']['id'] == WARRIORS)
        assert sub['partof']['name'] == 'Soturikissat'


class TestBookseriesSummary:
    """GET /api/bookseries/<id>/summary."""

    def test_discworld_facts(self, api_client):
        data = _get(api_client, f'/api/bookseries/{DISCWORLD}/summary')
        assert data['name'] == 'Kiekkomaailma'
        assert data['works'] == 34 and data['sub_works'] == 0
        assert [a['alt_name'] for a in data['authors']] == ['Terry Pratchett']
        first_fi = _rows(
            'SELECT min(e.pubyear) FROM suomisf.edition e JOIN suomisf.work '
            'w ON w.id = e.work_id WHERE w.bookseries_id = :s',
            s=DISCWORLD)[0][0]
        assert data['first_fi_year'] == first_fi == 1993
        assert data['publishers'] and data['publishers'][0]['works'] > 0
        assert data['subseries'] == [] and data['partof'] is None
        sf = data['genres'][0]
        assert sf['works'] == _rows(
            'SELECT count(*) FROM suomisf.work w JOIN suomisf.workgenre wg '
            'ON wg.work_id = w.id JOIN suomisf.genre g ON g.id = '
            'wg.genre_id WHERE w.bookseries_id = :s AND g.abbr = :a',
            s=DISCWORLD, a=sf['abbr'])[0][0]

    def test_summary_lists_the_series_tags_by_name(self, api_client):
        assert _get(
            api_client, f'/api/bookseries/{DISCWORLD}/summary')['tags'] == []
        tags = _rows('SELECT id, name, type_id FROM suomisf.tag '
                     'ORDER BY id LIMIT 2')
        session = new_session()
        try:
            for tag in tags:
                session.execute(text(
                    'INSERT INTO suomisf.bookseriestag (bookseries_id, '
                    'tag_id) VALUES (:s, :t)'), {'s': DISCWORLD, 't': tag.id})
            session.commit()
            data = _get(api_client, f'/api/bookseries/{DISCWORLD}/summary')
        finally:
            session.execute(text(
                'DELETE FROM suomisf.bookseriestag WHERE bookseries_id = :s'),
                {'s': DISCWORLD})
            session.commit()
            session.close()
        names = sorted(t.name for t in tags)
        assert [t['name'] for t in data['tags']] == sorted(
            names, key=str.lower)
        for t in data['tags']:
            assert set(t) == {'id', 'name', 'type'}
            assert t['type']['id'] and t['type']['name']

    def test_subseries_cards_oldest_first_with_counts(self, api_client):
        data = _get(api_client, f'/api/bookseries/{WARRIORS}/summary')
        subs = data['subseries']
        children = _rows('SELECT id FROM suomisf.bookseries '
                         'WHERE parent_id = :s', s=WARRIORS)
        assert len(subs) == len(children) == 10
        for s in subs:
            assert s['works'] == _rows(
                'SELECT count(*) FROM suomisf.work WHERE bookseries_id = :s',
                s=s['id'])[0][0]
        firsts = [s['first_year'] for s in subs if s['first_year']]
        assert firsts == sorted(firsts)
        assert data['sub_works'] == sum(s['works'] for s in subs) + sum(
            s.get('sub_works', 0) for s in subs)

    def test_a_subseries_names_its_parent(self, api_client):
        child = _rows('SELECT id FROM suomisf.bookseries WHERE '
                      'parent_id = :s LIMIT 1', s=WARRIORS)[0][0]
        data = _get(api_client, f'/api/bookseries/{child}/summary')
        assert data['partof'] == {'id': WARRIORS, 'name': 'Soturikissat'}

    def test_unknown_and_bad_ids(self, api_client):
        assert api_client.get('/api/bookseries/99999999/summary') \
            .status_code == 404
        assert api_client.get('/api/bookseries/x/summary').status_code == 400


class TestBookseriesBooks:
    """GET /api/bookindex?bookseries=<id> with the series' orders."""

    def test_series_order(self, api_client):
        data = _get(api_client,
                    f'/api/bookindex?bookseries={DISCWORLD}&sort=series'
                    '&rows=200')
        assert data['total'] == 34
        assert [w['bookseriesnum'] for w in data['works'][:4]] == \
            ['1', '2', '3', '4']
        assert data['works'][0]['title'] == 'Magian väri'

    def test_finnish_publication_order(self, api_client):
        works = _get(api_client,
                     f'/api/bookindex?bookseries={DISCWORLD}&sort=finnish'
                     '&rows=200')['works']
        assert works[0]['title'] == 'Noitasiskokset'
        assert works[1]['title'] == 'Mort'
        years = [w['first_edition']['pubyear'] for w in works]
        assert years == sorted(years)

    def test_covers_only_on_request(self, api_client):
        plain = _get(api_client, f'/api/bookindex?bookseries={DISCWORLD}')
        assert 'cover' not in plain['works'][0]
        covered = _get(api_client,
                       f'/api/bookindex?bookseries={DISCWORLD}&covers=1')
        assert 'cover' in covered['works'][0]
        assert any(w['cover'] for w in covered['works'])

    def test_bad_bookseries(self, api_client):
        assert api_client.get('/api/bookindex?bookseries=x').status_code \
            == 400
