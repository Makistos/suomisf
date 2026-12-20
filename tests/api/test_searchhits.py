"""
Tests for GET /api/searchhits, the site search with each hit's facts for
the search box and results page. The titles-only name matching has its
own tests (test_search.py).
"""

from types import SimpleNamespace

from sqlalchemy import text

from app.api import search_with_fts
from app.impl_searchhits import issue_title
from app.route_helpers import new_session


def _get(api_client, url, status=200):
    response = api_client.get(url)
    response.assert_status(status)
    return response.data if status == 200 else None


def _one(sql, **params):
    session = new_session()
    try:
        return session.execute(text(sql), params).first()
    finally:
        session.close()


class TestSearchHits:
    """The same hits as search_with_fts, in the same order, with facts."""

    def test_same_hits_and_order_as_search_with_fts(self, api_client):
        session = new_session()
        try:
            old = search_with_fts(session, 'asimov', True)
        finally:
            session.close()
        new = _get(api_client, '/api/searchhits?q=asimov&titles=1&limit=500')
        assert [(h['type'], h['id']) for h in new['hits']] == \
            [(h['type'], h['id']) for h in old]
        assert new['total'] == len(old)
        assert sum(new['counts'].values()) == new['total']

    def test_limit_keeps_total_and_counts(self, api_client):
        full = _get(api_client, '/api/searchhits?q=aikakone&limit=500')
        part = _get(api_client, '/api/searchhits?q=aikakone&limit=5')
        assert len(part['hits']) == 5
        assert part['total'] == full['total'] > 5
        assert part['counts'] == full['counts']
        default = _get(api_client, '/api/searchhits?q=aikakone')
        assert len(default['hits']) == min(50, full['total'])

    def test_work_facts(self, api_client):
        data = _get(api_client, '/api/searchhits?q=asimov&titles=1')
        work = next(h for h in data['hits'] if h['type'] == 'work')
        row = _one(
            'SELECT w.pubyear, wt.name FROM work w '
            'LEFT JOIN worktype wt ON wt.id = w.type WHERE w.id = :id',
            id=work['id'])
        assert work['year'] == row[0]
        assert work['kind'] == row[1]
        # an anthology without an author names its editors
        anthologies = [h for h in data['hits']
                       if h['type'] == 'work' and not h['author']]
        assert anthologies and all(h['editors'] for h in anthologies)
        assert any(h.get('img') for h in data['hits'])

    def test_story_and_person_facts(self, api_client):
        data = _get(api_client, '/api/searchhits?q=asimov&titles=1')
        story = next(h for h in data['hits'] if h['type'] == 'shortstory')
        row = _one('SELECT s.pubyear, st.name FROM shortstory s '
                   'LEFT JOIN storytype st ON st.id = s.story_type '
                   'WHERE s.id = :id', id=story['id'])
        assert (story['year'], story['kind']) == (row[0], row[1])
        person = next(h for h in data['hits'] if h['type'] == 'person')
        row = _one('SELECT dob, dod FROM person WHERE id = :id',
                   id=person['id'])
        assert (person['dob'], person['dod']) == (row[0], row[1])

    def test_bad_parameters(self, api_client):
        for url in ('/api/searchhits', '/api/searchhits?q=as',
                    '/api/searchhits?q=asimov&limit=0',
                    '/api/searchhits?q=asimov&limit=501',
                    '/api/searchhits?q=asimov&limit=x'):
            _get(api_client, url, 400)


class TestIssueTitle:
    """A magazine issue's header when it has no title."""

    def test_number_and_year(self):
        row = SimpleNamespace(magazine='Portti', number=2, number_extra=None,
                              count=None, cover_number=None, year=2001)
        assert issue_title(row) == 'Portti 2/2001'

    def test_falls_back_to_count_cover_number_or_year(self):
        base = {'magazine': 'Tähtivaeltaja', 'number': None,
                'number_extra': 'B', 'cover_number': None, 'year': 1990}
        assert issue_title(SimpleNamespace(count=7, **base)) == \
            'Tähtivaeltaja 7B/1990'
        assert issue_title(SimpleNamespace(
            count=None, **{**base, 'cover_number': '3', 'number_extra': ''})
        ) == 'Tähtivaeltaja 3/1990'
        assert issue_title(SimpleNamespace(
            count=None, **{**base, 'year': None, 'number_extra': ''})) == \
            'Tähtivaeltaja'
