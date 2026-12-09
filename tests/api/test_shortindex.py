"""
SuomiSF API: the paged short story index (GET /api/shortindex).

The new short story index (docs/ui-redesign/pages/short-index.md in the
frontend): every story, filtered, sorted and paged on the server. POST
/api/searchshorts stays for the current page. Expected values come from SQL.
"""

from sqlalchemy import text

from app.route_helpers import new_session

PERSON_SQL = ("(p.name ILIKE :q || '%' OR p.alt_name ILIKE :q || '%' OR "
              "p.name ILIKE '% ' || :q || '%' OR "
              "p.alt_name ILIKE '% ' || :q || '%')")


def _rows(sql, **params):
    session = new_session()
    try:
        return session.execute(text(sql), params).all()
    finally:
        session.close()


def _get(client, query=''):
    response = client.get(f'/api/shortindex{query}')
    response.assert_status(200)
    return response.data


def _person_stories(q, role=None):
    return {r[0] for r in _rows(
        'SELECT DISTINCT c.shortstory_id FROM suomisf.storycontributor c '
        'JOIN suomisf.person p ON p.id IN (c.person_id, c.real_person_id) '
        f'WHERE {PERSON_SQL}' + (' AND c.role_id = :r' if role else ''),
        q=q, r=role)}


class TestShortIndex:
    """Paging, the row payload, filters and sorts."""

    def test_every_story_one_page_at_a_time(self, api_client):
        data = _get(api_client)
        assert data['total'] == _rows(
            'SELECT count(*) FROM suomisf.shortstory')[0][0]
        assert (data['page'], data['rows'], len(data['shorts'])) == \
            (1, 50, 50)
        second = _get(api_client, '?page=2')['shorts']
        assert {s['id'] for s in second}.isdisjoint(
            {s['id'] for s in data['shorts']})
        assert len(_get(api_client, '?rows=25')['shorts']) == 25

    def test_row_payload(self, api_client):
        s = _get(api_client, '?person=Sinisalo&role=1')['shorts'][0]
        assert set(s) >= {'id', 'title', 'orig_title', 'pubyear', 'lang',
                          'type', 'genres', 'contributors', 'editions',
                          'issues', 'awarded', 'matched_roles'}
        assert s['type']['name']
        assert all({'person', 'role'} <= set(c) for c in s['contributors'])
        assert 1 in s['matched_roles']

    def test_person_matches_every_role_by_default(self, api_client):
        expected = _person_stories('Sinisalo')
        data = _get(api_client, '?person=Sinisalo&rows=50')
        assert data['total'] == len(expected) > 0

    def test_role_narrows_the_person(self, api_client):
        writer = _person_stories('Sinisalo', 1)
        data = _get(api_client, '?person=Sinisalo&role=1')
        assert data['total'] == len(writer)
        assert data['total'] < _get(api_client, '?person=Sinisalo')['total']
        assert all(1 in s['matched_roles'] for s in data['shorts'])

    def test_title_original_title_and_years(self, api_client):
        data = _get(api_client, '?orig_title=the&year_min=1950'
                    '&year_max=1959&rows=50')
        assert data['total'] == _rows(
            "SELECT count(*) FROM suomisf.shortstory WHERE (orig_title "
            "ILIKE 'the%' OR orig_title ILIKE '% the%') AND pubyear "
            "BETWEEN 1950 AND 1959")[0][0]
        assert all(1950 <= s['pubyear'] <= 1959 for s in data['shorts'])
        assert _get(api_client, '?title=kissa')['total'] > 0

    def test_types_several_and_awarded_only(self, api_client):
        data = _get(api_client, '?type=4,5')
        assert data['total'] == _rows(
            'SELECT count(*) FROM suomisf.shortstory '
            'WHERE story_type IN (4, 5)')[0][0]
        assert {s['type']['id'] for s in data['shorts']} <= {4, 5}
        awarded = _get(api_client, '?awarded=1')
        assert awarded['total'] == _rows(
            'SELECT count(DISTINCT story_id) FROM suomisf.awarded '
            'WHERE story_id IS NOT NULL')[0][0]
        assert all(s['awarded'] for s in awarded['shorts'])

    def test_magazine(self, api_client):
        mag = 47  # Tähtivaeltaja
        data = _get(api_client, f'?magazine={mag}')
        assert data['total'] == _rows(
            'SELECT count(DISTINCT c.shortstory_id) FROM suomisf.issuecontent '
            'c JOIN suomisf.issue i ON i.id = c.issue_id WHERE '
            'i.magazine_id = :m', m=mag)[0][0] > 0
        assert all(any(i['magazine']['id'] == mag for i in s['issues'])
                   for s in data['shorts'])

    def test_sorts(self, api_client):
        titles = [s['title'] for s in _get(api_client, '?sort=title')
                  ['shorts']]
        ids = [s['id'] for s in _get(api_client, '?sort=title')['shorts']]
        assert ids == [r[0] for r in _rows(
            'SELECT id FROM suomisf.shortstory ORDER BY title, id LIMIT 50')]
        assert titles
        years = [s['pubyear'] for s in _get(api_client, '?sort=year')
                 ['shorts']]
        assert years == sorted(years)
        newest = _get(api_client, '?sort=newest')['shorts']
        assert newest[0]['pubyear'] is not None
        authors = _get(api_client, '?sort=author&person=Sinisalo&role=1')
        assert authors['total'] > 0

    def test_nationality(self, api_client):
        country = _rows("SELECT id FROM suomisf.country "
                        "WHERE name = 'Suomi'")[0][0]
        data = _get(api_client, f'?nationality={country}')
        assert data['total'] == _rows(
            'SELECT count(DISTINCT c.shortstory_id) FROM '
            'suomisf.storycontributor c JOIN suomisf.person p ON '
            'p.id = c.person_id WHERE c.role_id = 1 AND '
            'p.nationality_id = :n', n=country)[0][0] > 0
        # Combines with the other filters.
        both = _get(api_client, f'?nationality={country}&awarded=1')
        assert 0 < both['total'] < data['total']

    def test_bad_parameters(self, api_client):
        for query in ('?rows=7', '?page=0', '?sort=x', '?role=9', '?role=x',
                      '?type=a', '?magazine=x', '?year_min=x',
                      '?nationality=x'):
            assert api_client.get(f'/api/shortindex{query}').status_code \
                == 400, query
