"""
SuomiSF API: the new latest additions and changes pages.

Latest additions use the index endpoints' "added" order (newest record
first) and a page of 20, plus GET /api/latesteditions; the change log is
GET /api/changefeed: grouped by object, day, action and user, with per-day
counts, paged by day, and user names for admins only (owner, 2026-11-23).
Expected values come from SQL on the test database.
"""

from datetime import datetime, timedelta

from sqlalchemy import text

from app.route_helpers import new_session
from .test_works import TEST_ADMIN_NAME, TEST_ADMIN_PASSWORD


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


def _get(client, path):
    response = client.get(path)
    response.assert_status(200)
    return response.data


class TestLatestAdditions:
    """The newest records first, 20 at a time."""

    def test_works_stories_and_people_newest_first(self, api_client):
        for path, key, table in (
                ('/api/bookindex?sort=added&rows=20', 'works', 'work'),
                ('/api/shortindex?sort=added&rows=20', 'shorts', 'shortstory'),
                ('/api/peopleindex?sort=added&rows=20', 'people',
                 'person')):
            data = _get(api_client, path)
            ids = [r['id'] for r in data[key]]
            assert len(ids) == 20, path
            expected = [r[0] for r in _rows(
                f'SELECT id FROM suomisf.{table} '
                + ("WHERE coalesce(trim(name), '') <> '' "
                   if table == 'person' else '')
                + 'ORDER BY id DESC LIMIT 20')]
            assert ids == expected, path
            second = _get(api_client, path + '&page=2')[key]
            assert {r['id'] for r in second}.isdisjoint(ids)

    def test_latest_editions(self, api_client):
        data = _get(api_client, '/api/latesteditions?rows=20')
        assert [e['id'] for e in data['editions']] == [r[0] for r in _rows(
            'SELECT id FROM suomisf.edition ORDER BY id DESC LIMIT 20')]
        assert data['total'] == _rows(
            'SELECT count(*) FROM suomisf.edition')[0][0]
        assert {'title', 'work', 'pubyear', 'version', 'editionnum',
                'translators', 'owned'} <= set(data['editions'][0])
        page2 = _get(api_client, '/api/latesteditions?rows=20&page=2')
        assert {e['id'] for e in page2['editions']}.isdisjoint(
            {e['id'] for e in data['editions']})
        assert api_client.get('/api/latesteditions?rows=7').status_code == 400


def _add_log(rows):
    """Log rows dated today, removed again by the caller."""
    ids = []
    session = new_session()
    try:
        for r in rows:
            ids.append(session.execute(text(
                'INSERT INTO suomisf.log (table_name, field_name, table_id, '
                'object_name, action, user_id, old_value, date) VALUES (:t, '
                ':f, :i, :o, :a, :u, :v, :d) RETURNING id'), r).scalar())
        session.commit()
    finally:
        session.close()
    return ids


class TestChangeFeed:
    """GET /api/changefeed."""

    def _fixture(self):
        uid = _rows('SELECT id FROM suomisf.user ORDER BY id LIMIT 1')[0][0]
        work = _rows('SELECT id FROM suomisf.work ORDER BY id LIMIT 1')[0][0]
        now = datetime.now()
        rows = [{'t': 'Teos', 'f': f, 'i': work, 'o': 'ZZFEED teos',
                 'a': 'Päivitys', 'u': uid, 'v': 'vanha',
                 'd': now - timedelta(minutes=m)}
                for f, m in (('Asiasanat', 1), ('Linkit', 2),
                             ('Asiasanat', 3))]
        rows.append({'t': 'Henkilö', 'f': None, 'i': 1,
                     'o': 'ZZFEED henkilö', 'a': 'Uusi', 'u': uid, 'v': None,
                     'd': now})
        return work, _add_log(rows)

    def test_groups_join_the_fields_and_counts_add_up(self, api_client):
        work, ids = self._fixture()
        try:
            data = _get(api_client, '/api/changefeed?q=ZZFEED')
            items = [i for d in data['days'] for i in d['items']]
            teos = next(i for i in items if i['table_name'] == 'Teos')
            assert teos['fields'] == ['Asiasanat', 'Linkit']
            assert teos['count'] == 3 and teos['work_id'] == work
            assert teos['action'] == 'Päivitys'
            assert data['total'] == 4
            assert sum(d['count'] for d in data['per_day']) == data['total']
            assert any(i['table_name'] == 'Henkilö' for i in items)
        finally:
            _exec('DELETE FROM suomisf.log WHERE id = ANY(:i)', i=ids)

    def test_visitors_get_no_user_names_or_old_values(self, api_client):
        _, ids = self._fixture()
        try:
            data = _get(api_client, '/api/changefeed?q=ZZFEED')
            item = data['days'][0]['items'][0]
            assert 'user' not in item and 'old_value' not in item
            assert data['users'] == []
            api_client.login(TEST_ADMIN_NAME, TEST_ADMIN_PASSWORD)
            admin = _get(api_client, '/api/changefeed?q=ZZFEED')
            assert admin['days'][0]['items'][0]['user']['name']
            assert admin['users']
        finally:
            _exec('DELETE FROM suomisf.log WHERE id = ANY(:i)', i=ids)

    def test_filters(self, api_client):
        _, ids = self._fixture()
        try:
            teos = _get(api_client, '/api/changefeed?q=ZZFEED&type=Teos')
            assert {i['table_name'] for d in teos['days']
                    for i in d['items']} == {'Teos'}
            added = _get(api_client, '/api/changefeed?q=ZZFEED&action=lisatty')
            assert {i['action'] for d in added['days']
                    for i in d['items']} == {'Uusi'}
            other = _get(api_client, '/api/changefeed?type=muut')
            assert all(i['table_name'] not in ('Teos', 'Painos', 'Asiasana',
                                               'Henkilö')
                       for d in other['days'] for i in d['items'])
        finally:
            _exec('DELETE FROM suomisf.log WHERE id = ANY(:i)', i=ids)

    def test_paged_by_day(self, api_client):
        data = _get(api_client, '/api/changefeed?period=365&days=2')
        assert len(data['days']) <= 2
        dates = [d['date'] for d in data['days']]
        assert dates == sorted(dates, reverse=True)
        if data['next_before']:
            older = _get(api_client, '/api/changefeed?period=365&days=2'
                         f'&before={data["next_before"]}')
            assert all(d['date'] < dates[-1] for d in older['days'])

    def test_bad_parameters(self, api_client):
        for query in ('?period=x', '?days=0', '?action=x', '?before=x'):
            assert api_client.get(f'/api/changefeed{query}').status_code \
                == 400, query
