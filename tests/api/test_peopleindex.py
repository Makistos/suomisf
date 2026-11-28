"""
SuomiSF API: the people list.

GET /api/people/ is the current page's list (PrimeReact's query string); the
bugs found while planning the new list are fixed there (owner, 2026-11-22).
GET /api/peopleindex is the new list page's endpoint (docs/ui-redesign/pages/
people-list.md in the frontend): readable parameters and each person's own
counts per production role. Expected values come from SQL.
"""

from sqlalchemy import text

from app.route_helpers import new_session

KING = 'King, Stephen'


def _rows(sql, **params):
    session = new_session()
    try:
        return session.execute(text(sql), params).all()
    finally:
        session.close()


def _old(client, query):
    response = client.get(f'/api/people/?first=0&rows=20&{query}')
    assert response.status_code == 200, response.json
    return response.json


def _new(client, query=''):
    response = client.get(f'/api/peopleindex{query}')
    response.assert_status(200)
    return response.data


class TestOldListBugs:
    """The current page's list: the four bugs in people-list.md."""

    def test_sort_by_work_count_both_ways(self, api_client):
        most = _old(api_client, 'sortField=workcount&sortOrder=-1')['people']
        counts = [p['workcount'] for p in most]
        assert counts == sorted(counts, reverse=True) and counts[0] > 0
        least = _old(api_client, 'sortField=workcount&sortOrder=1')['people']
        counts = [p['workcount'] for p in least]
        assert counts == sorted(counts)

    def test_roles_filter(self, api_client):
        body = _old(api_client,
                    'filters_roles_value=K%C3%A4%C3%A4nt%C3%A4j%C3%A4'
                    '&filters_roles_matchMode=equals')
        assert body['totalRecords'] > 0
        assert all('Kääntäjä' in p['roles'] for p in body['people'])

    def test_nationality_sort_follows_the_direction(self, api_client):
        down = _old(api_client, 'sortField=nationality&sortOrder=-1')['people']
        names = [p['nationality']['name'] for p in down if p['nationality']]
        assert names and names == sorted(names, reverse=True)

    def test_empty_years_last_when_newest_first(self, api_client):
        people = _old(api_client, 'sortField=dob&sortOrder=-1')['people']
        assert people[0]['dob'] is not None

    def test_match_mode_before_value(self, api_client):
        a = _old(api_client, 'filters_name_value=Asi'
                 '&filters_name_matchMode=startsWith')
        b = _old(api_client, 'filters_name_matchMode=startsWith'
                 '&filters_name_value=Asi')
        assert a['totalRecords'] == b['totalRecords'] > 0


COUNTS = {
    'works': 'SELECT count(DISTINCT work_id) FROM suomisf.workcontributor '
             'WHERE person_id = :p AND role_id = 1',
    'stories': 'SELECT count(DISTINCT shortstory_id) FROM '
               'suomisf.storycontributor WHERE person_id = :p AND role_id = 1',
    'translations': 'SELECT count(DISTINCT e.work_id) FROM '
                    'suomisf.editioncontributor c JOIN suomisf.edition e ON '
                    'e.id = c.edition_id WHERE c.person_id = :p AND '
                    'c.role_id = 2',
    'edited': 'SELECT count(DISTINCT work_id) FROM suomisf.workcontributor '
              'WHERE person_id = :p AND role_id = 3',
    'covers': 'SELECT count(DISTINCT edition_id) FROM '
              'suomisf.editioncontributor WHERE person_id = :p AND '
              'role_id = 4',
    'illustrations': 'SELECT count(DISTINCT e.work_id) FROM '
                     'suomisf.editioncontributor c JOIN suomisf.edition e ON '
                     'e.id = c.edition_id WHERE c.person_id = :p AND '
                     'c.role_id = 5',
}


class TestPeopleIndex:
    """GET /api/peopleindex."""

    def test_pages_and_totals(self, api_client):
        data = _new(api_client)
        total = _rows("SELECT count(*) FROM suomisf.person "
                      "WHERE coalesce(trim(name), '') <> ''")[0][0]
        assert data['total'] == total
        assert (data['page'], data['rows'], len(data['people'])) == \
            (1, 50, 50)
        second = _new(api_client, '?page=2')['people']
        assert {p['id'] for p in second}.isdisjoint(
            {p['id'] for p in data['people']})
        assert len(_new(api_client, '?rows=200')['people']) == 200

    def test_row_has_own_counts_per_role(self, api_client):
        data = _new(api_client, '?q=King%2C+Stephen')
        king = next(p for p in data['people'] if p['name'] == KING)
        for key, sql in COUNTS.items():
            assert king['counts'][key] == _rows(sql, p=king['id'])[0][0], key
        assert king['counts']['works'] > 10
        assert set(king) >= {'id', 'name', 'alt_name', 'dob', 'dod',
                             'nationality', 'counts', 'roles'}
        assert 1 in king['roles'] and 6 not in king['roles']

    def test_name_search_from_the_start_of_a_word(self, api_client):
        people = _new(api_client, '?q=king&rows=200')['people']
        assert KING in [p['name'] for p in people]
        # From the start of a word of the name or the alternative name:
        # not Buckingham or Hawking (people-list.md).
        for p in people:
            words = ' '.join([p['name'], p['alt_name'] or '']).replace(
                ',', ' ').replace('-', ' ').split()
            assert any(w.lower().startswith('king') for w in words), p

    def test_letter(self, api_client):
        people = _new(api_client, '?initial=%C3%84&rows=200')['people']
        assert all(p['name'][0].upper() == 'Ä' for p in people)

    def test_role_filter(self, api_client):
        data = _new(api_client, '?role=2&rows=200')
        expected = _rows(
            'SELECT count(DISTINCT person_id) FROM (SELECT person_id FROM '
            'suomisf.workcontributor WHERE role_id = 2 UNION SELECT '
            'person_id FROM suomisf.editioncontributor WHERE role_id = 2 '
            'UNION SELECT person_id FROM suomisf.storycontributor WHERE '
            "role_id = 2) x JOIN suomisf.person p ON p.id = x.person_id "
            "WHERE coalesce(trim(p.name), '') <> ''")[0][0]
        assert data['total'] == expected
        assert all(2 in p['roles'] for p in data['people'])

    def test_nationality_and_birth_years(self, api_client):
        nat = _rows("SELECT nationality_id FROM suomisf.person "
                    "WHERE name = :n", n=KING)[0][0]
        data = _new(api_client, f'?nationality={nat}&born_min=1940'
                    '&born_max=1950&rows=200')
        assert data['total'] > 0
        for p in data['people']:
            assert p['nationality']['id'] == nat
            assert 1940 <= p['dob'] <= 1950

    def test_sort_by_each_count_both_ways(self, api_client):
        for key, sort in (('works', 'works'), ('translations',
                          'translations'), ('covers', 'covers')):
            down = [p['counts'][key] for p in
                    _new(api_client, f'?sort={sort}&dir=desc')['people']]
            assert down == sorted(down, reverse=True) and down[0] > 0, key
            up = [p['counts'][key] for p in
                  _new(api_client, f'?sort={sort}&dir=asc')['people']]
            assert up == sorted(up), key

    def test_years_and_nationality_sort_with_empty_values_last(
            self, api_client):
        for sort in ('born', 'died', 'nationality'):
            for d in ('asc', 'desc'):
                total = _new(api_client)['total']
                last = (total + 199) // 200
                tail = _new(api_client, f'?sort={sort}&dir={d}&rows=200'
                            f'&page={last}')['people']
                head = _new(api_client, f'?sort={sort}&dir={d}')['people']
                key = {'born': 'dob', 'died': 'dod'}.get(sort)
                value = (lambda p: p[key]) if key else \
                    (lambda p: p['nationality'])
                assert value(head[0]) is not None, (sort, d)
                assert value(tail[-1]) is None, (sort, d)

    def test_name_sort_and_nameless_records_only_on_request(
            self, api_client):
        names = [p['name'] for p in _new(api_client, '?sort=name&dir=desc')
                 ['people']]
        assert names[0] > names[-1]
        nameless = _rows("SELECT id FROM suomisf.person "
                         "WHERE coalesce(trim(name), '') = ''")
        if nameless:
            listed = _new(api_client, '?unnamed=1&sort=name&rows=200')
            assert listed['total'] == _new(api_client)['total'] + \
                len(nameless)

    def test_bad_parameters(self, api_client):
        for query in ('?rows=7', '?page=0', '?sort=x', '?dir=up',
                      '?role=9', '?role=x', '?nationality=x',
                      '?born_min=x', '?initial=AB'):
            assert api_client.get(f'/api/peopleindex{query}').status_code \
                == 400, query
