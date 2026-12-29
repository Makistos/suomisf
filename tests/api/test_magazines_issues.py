"""
SuomiSF API Magazine and Issue Tests

Tests for magazine and issue endpoints not covered by other test files.
Includes CRUD operations, tags, contributors, covers, and sizes.

Note: Run tests/scripts/setup_test_db.py before running these tests.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from sqlalchemy import text

from app.route_helpers import new_session
from .base_test import BaseAPITest
from .test_works import TEST_ADMIN_NAME, TEST_ADMIN_PASSWORD

if TYPE_CHECKING:
    from flask.testing import FlaskClient


# -------------------------------------------------------------------
# Shared fixtures
# -------------------------------------------------------------------

@pytest.fixture
def admin_client(api_client):
    """Get an API client logged in as admin."""
    api_client.login(TEST_ADMIN_NAME, TEST_ADMIN_PASSWORD)
    return api_client


# -------------------------------------------------------------------
# Test data
# -------------------------------------------------------------------

# Magazine 12 is Finncon-lehti (no issues)
BASIC_MAGAZINE_ID = 12

# Magazine 30 is Legolas (has issues)
MAGAZINE_WITH_ISSUES_ID = 30

# Issue 75 is Alienisti 1/2008
BASIC_ISSUE_ID = 75

# Magazine 47 is Tähtivaeltaja; issue 767 is its 2 / 2000
TAHTIVAELTAJA_ID = 47
TAHTIVAELTAJA_2_2000 = 767
EDITOR_ROLE = 7  # Päätoimittaja


def _rows(sql, **params):
    session = new_session()
    try:
        return session.execute(text(sql), params).all()
    finally:
        session.close()


# Tag 1 for tag tests
TAG_ID = 1


# -------------------------------------------------------------------
# Magazine Test Classes
# -------------------------------------------------------------------

class TestMagazineList(BaseAPITest):
    """Tests for GET /api/magazines endpoint."""

    def test_magazines_list_has_required_fields(self, api_client):
        """GET /api/magazines should return 200.

        Also checks:
        - GET /api/magazines returns list format.
        - Magazines in list have required fields.
        """
        response = api_client.get('/api/magazines')
        response.assert_success()

        data = response.data
        assert isinstance(data, list), "Response should be a list"

        if response.data and len(response.data) > 0:
            magazine = response.data[0]
            assert 'id' in magazine, "Magazine missing 'id'"
            assert 'name' in magazine, "Magazine missing 'name'"


class TestMagazineGet(BaseAPITest):
    """Tests for GET /api/magazines/{id} endpoint."""

    def test_magazine_get_has_fields(self, api_client):
        """GET /api/magazines/{id} should return 200.

        Also checks:
        - Magazine response has required fields.
        """
        response = api_client.get(f'/api/magazines/{BASIC_MAGAZINE_ID}')
        response.assert_success()

        data = response.data
        assert 'id' in data, "Magazine missing 'id'"
        assert 'name' in data, "Magazine missing 'name'"

    def test_current_editor_is_the_latest_issues_editor(self, api_client):
        """The magazine page shows only the current editor (owner,
        2026-11-22): the Päätoimittaja of the latest issue that names one,
        with that issue."""
        latest = _rows(
            'SELECT i.id, i.cover_number FROM suomisf.issue i WHERE '
            'i.magazine_id = :m AND EXISTS (SELECT 1 FROM '
            'suomisf.issuecontributor c WHERE c.issue_id = i.id AND '
            'c.role_id = :r) ORDER BY i.count DESC NULLS LAST, i.year DESC, '
            'i.number DESC, i.id DESC LIMIT 1',
            m=TAHTIVAELTAJA_ID, r=EDITOR_ROLE)[0]
        editors = {r[0] for r in _rows(
            'SELECT person_id FROM suomisf.issuecontributor WHERE '
            'issue_id = :i AND role_id = :r', i=latest.id, r=EDITOR_ROLE)}
        data = api_client.get(f'/api/magazines/{TAHTIVAELTAJA_ID}').data
        assert data['current_issue'] == {'id': latest.id,
                                         'cover_number': latest.cover_number}
        assert {p['id'] for p in data['current_editors']} == editors
        assert {'id', 'name', 'alt_name'} <= set(data['current_editors'][0])

    def test_no_issues_no_current_editor(self, api_client):
        data = api_client.get(f'/api/magazines/{BASIC_MAGAZINE_ID}').data
        assert data['current_editors'] == []
        assert data['current_issue'] is None

    def test_magazine_get_invalid_id(self, api_client):
        """GET /api/magazines/{invalid} returns 400."""
        response = api_client.get('/api/magazines/invalid')
        assert response.status_code == 400


class TestMagazineUpdate(BaseAPITest):
    """Tests for PUT /api/magazines endpoint.

    Note: The endpoint requires data wrapped in 'data' key and specific fields.
    """

    def test_update_magazine_with_auth(self, admin_client):
        """PUT /api/magazines with auth processes request."""
        # Get current magazine data first
        get_resp = admin_client.get(f'/api/magazines/{BASIC_MAGAZINE_ID}')
        if get_resp.status_code != 200:
            pytest.skip('Cannot get magazine data')

        current = get_resp.data
        response = admin_client.put('/api/magazines', data={
            'data': {
                'id': BASIC_MAGAZINE_ID,
                'name': current.get('name', 'Test'),
                'type': current.get('type', 0)
            }
        })
        assert response.status_code == 200

    def test_update_magazine_missing_data(self, admin_client):
        """PUT /api/magazines with missing data returns error."""
        response = admin_client.put('/api/magazines', data={'data': {}})
        # Should return 400 for missing fields
        assert response.status_code == 400


class TestMagazineUpdatePublisher(BaseAPITest):
    """PUT /api/magazines with a null or changed publisher.

    The edit form sends publisher: null for a magazine without one; this
    used to raise a TypeError (500). Each test uses its own magazine,
    deleted afterwards so counts in later snapshot tests are unaffected.
    """

    @pytest.fixture
    def magazine_id(self, admin_client):
        response = admin_client.post('/api/magazines', data={
            'data': {'name': 'PYTEST publisher update', 'publisher': None,
                     'type': {'id': 1, 'name': 'Fanzine'}}
        })
        assert response.status_code == 201, response.data
        magazine_id = int(response.data)
        yield magazine_id
        admin_client.delete(f'/api/magazines/{magazine_id}')

    def _publisher_id(self, admin_client, magazine_id):
        response = admin_client.get(f'/api/magazines/{magazine_id}')
        assert response.status_code == 200
        publisher = response.data.get('publisher')
        return publisher['id'] if publisher else None

    def test_update_with_null_publisher(self, admin_client, magazine_id):
        response = admin_client.put('/api/magazines', data={
            'data': {'id': magazine_id, 'name': 'PYTEST publisher update 2',
                     'publisher': None, 'type': {'id': 1, 'name': 'Fanzine'}}
        })
        assert response.status_code == 200, response.data
        assert self._publisher_id(admin_client, magazine_id) is None

    def test_set_and_clear_publisher(self, admin_client, magazine_id):
        response = admin_client.put('/api/magazines', data={
            'data': {'id': magazine_id, 'publisher': {'id': 1}}
        })
        assert response.status_code == 200, response.data
        assert self._publisher_id(admin_client, magazine_id) == 1

        response = admin_client.put('/api/magazines', data={
            'data': {'id': magazine_id, 'publisher': None}
        })
        assert response.status_code == 200, response.data
        assert self._publisher_id(admin_client, magazine_id) is None

    def test_update_with_null_type(self, admin_client, magazine_id):
        response = admin_client.put('/api/magazines', data={
            'data': {'id': magazine_id, 'type': None}
        })
        assert response.status_code == 200, response.data


class TestMagazineStubs(BaseAPITest):
    """GET /api/magazines/{id}/publisher and /api/magazines/{id}/tags.

    Both handlers are stubs that return ("", 0): an answer with status 0
    and no body, which no HTTP client can read. The frontend calls
    neither. Pinned as they are so that the FastAPI migration has to
    decide about them instead of changing them unseen.
    """

    @pytest.mark.parametrize('what', ['publisher', 'tags'])
    def test_stub_answers_status_0_without_a_body(
        self, client: FlaskClient, what: str
    ) -> None:
        response = client.get(f'/api/magazines/{BASIC_MAGAZINE_ID}/{what}')

        assert response.status_code == 0
        assert response.get_data() == b''

    @pytest.mark.parametrize('what', ['publisher', 'tags'])
    def test_stub_does_not_look_at_the_id(
        self, client: FlaskClient, what: str
    ) -> None:
        response = client.get(f'/api/magazines/abc/{what}')

        assert response.status_code == 0
        assert response.get_data() == b''


# -------------------------------------------------------------------
# Issue Test Classes
# -------------------------------------------------------------------

class TestIssueGet(BaseAPITest):
    """Tests for GET /api/issues/{id} endpoint."""

    def test_issue_get_has_fields(self, api_client):
        """GET /api/issues/{id} should return 200.

        Also checks:
        - Issue response has required fields.
        """
        response = api_client.get(f'/api/issues/{BASIC_ISSUE_ID}')
        response.assert_success()

        data = response.data
        assert 'id' in data, "Issue missing 'id'"

    def test_previous_and_next_issue_named(self, api_client):
        """Named previous / next: the neighbours by running count, with
        their cover numbers."""
        data = api_client.get(f'/api/issues/{TAHTIVAELTAJA_2_2000}').data
        prev = _rows('SELECT cover_number FROM suomisf.issue WHERE id = :i',
                     i=data['prev'])[0][0]
        nxt = _rows('SELECT cover_number FROM suomisf.issue WHERE id = :i',
                    i=data['next'])[0][0]
        assert data['prev_cover_number'] == prev == '1 / 2000'
        assert data['next_cover_number'] == nxt == '3 / 2000'

    def test_issue_get_invalid_id(self, api_client):
        """GET /api/issues/{invalid} returns 400."""
        response = api_client.get('/api/issues/invalid')
        assert response.status_code == 400


class TestIssueUpdate(BaseAPITest):
    """Tests for PUT /api/issues endpoint.

    Note: The endpoint requires specific fields like 'size'.
    """

    def test_update_issue_with_auth(self, admin_client):
        """PUT /api/issues with auth processes request."""
        # Get current issue data first
        get_resp = admin_client.get(f'/api/issues/{BASIC_ISSUE_ID}')
        if get_resp.status_code != 200:
            pytest.skip('Cannot get issue data')

        current = get_resp.data
        # Size must be a dict with 'id' key, not an int
        size_data = current.get('size', {})
        size_id = size_data.get('id', 1) if isinstance(size_data, dict) else 1
        response = admin_client.put('/api/issues', data={
            'id': BASIC_ISSUE_ID,
            'size': {'id': size_id}
        })
        assert response.status_code == 200

    def test_update_issue_missing_id(self, admin_client):
        """PUT /api/issues with missing id returns error."""
        response = admin_client.put('/api/issues', data={'size': {'id': 1}})
        # Should return 400 for missing fields
        assert response.status_code == 400


class TestIssueDelete(BaseAPITest):
    """DELETE /api/issues/{id}: whatever the issue has goes with it. With
    contributors or a cover image it used to answer 500."""

    # what an issue can have: the table, its other columns, their values
    PARTS = {
        'contributor': ('issuecontributor', 'person_id, role_id', '1, 7'),
        'editor': ('issueeditor', 'person_id', '1'),
        'cover': ('issueimage', 'image_src', "'pytest.jpg'"),
        'story': ('issuecontent', 'shortstory_id',
                  '(SELECT min(id) FROM suomisf.shortstory)'),
        'tag': ('issuetag', 'tag_id', '1'),
    }

    def _run(self, *statements, **params):
        session = new_session()
        try:
            for sql in statements:
                session.execute(text(sql), params)
            session.commit()
        finally:
            session.close()

    @pytest.fixture
    def issue_id(self, admin_client):
        response = admin_client.post('/api/issues', data={
            'magazine_id': BASIC_MAGAZINE_ID, 'number': 1, 'year': 2099})
        assert response.status_code == 201, response.data
        issue_id = int(response.data)
        yield issue_id
        # nothing is left when the delete works
        self._run(*[f'DELETE FROM suomisf.{table} WHERE issue_id = :id'
                    for table, _, _ in self.PARTS.values()],
                  'DELETE FROM suomisf.issue WHERE id = :id', id=issue_id)

    @pytest.mark.parametrize('parts', [[x] for x in PARTS] + [list(PARTS)],
                             ids=[*PARTS, 'everything'])
    def test_delete_issue(self, admin_client, issue_id, parts):
        story = _rows('SELECT min(id) FROM suomisf.shortstory')
        for table, columns, values in (self.PARTS[x] for x in parts):
            self._run(f'INSERT INTO suomisf.{table} (issue_id, {columns})'
                      f' VALUES (:id, {values})', id=issue_id)
        response = admin_client.delete(f'/api/issues/{issue_id}')
        assert response.status_code == 200, response.data
        assert _rows('SELECT id FROM suomisf.issue WHERE id = :id',
                     id=issue_id) == []
        for table, _, _ in self.PARTS.values():
            assert _rows(f'SELECT 1 FROM suomisf.{table}'
                         ' WHERE issue_id = :id', id=issue_id) == []
        # its people and stories stay
        assert _rows('SELECT id FROM suomisf.person WHERE id = 1')
        assert _rows('SELECT min(id) FROM suomisf.shortstory') == story


class TestIssueContributors(BaseAPITest):
    """Tests for /api/issues/{id}/contributors endpoints."""

    def test_contributors_get_returns_200(self, api_client):
        """GET /api/issues/{id}/contributors should return 200."""
        url = f'/api/issues/{BASIC_ISSUE_ID}/contributors'
        response = api_client.get(url)
        response.assert_success()

    def test_contributors_get_returns_data(self, api_client):
        """GET /api/issues/{id}/contributors returns data structure."""
        url = f'/api/issues/{BASIC_ISSUE_ID}/contributors'
        response = api_client.get(url)
        response.assert_success()

    def test_contributors_get_nonexistent(self, api_client):
        """GET /api/issues/{nonexistent}/contributors handles gracefully."""
        response = api_client.get('/api/issues/999999999/contributors')
        assert response.status_code == 200

    def test_contributors_get_invalid_id(self, api_client):
        """GET /api/issues/{invalid}/contributors returns 400."""
        response = api_client.get('/api/issues/invalid/contributors')
        assert response.status_code == 400

    def test_contributors_update_with_auth(self, admin_client):
        """POST /api/issues/{id}/contributors with auth processes."""
        url = f'/api/issues/{BASIC_ISSUE_ID}/contributors'
        response = admin_client.post(url, data=[])
        assert response.status_code == 200


class TestIssueTags(BaseAPITest):
    """Tests for /api/issues/{id}/tags endpoints."""

    def test_issue_tags_get_returns_data(self, api_client):
        """GET /api/issues/{id}/tags should return 200.

        Also checks:
        - GET /api/issues/{id}/tags returns data structure.
        """
        response = api_client.get(f'/api/issues/{BASIC_ISSUE_ID}/tags')
        response.assert_success()

        data = response.data
        if data is not None:
            assert isinstance(data, (list, dict))

    def test_issue_tags_get_invalid_id(self, api_client):
        """GET /api/issues/{invalid}/tags returns 400."""
        response = api_client.get('/api/issues/invalid/tags')
        assert response.status_code == 400

    def test_add_tag_with_auth(self, admin_client):
        """PUT /api/issue/{id}/tags/{tagid} with auth processes."""
        url = f'/api/issue/{BASIC_ISSUE_ID}/tags/{TAG_ID}'
        response = admin_client.put(url)
        assert response.status_code == 200

    def test_add_tag_invalid_ids(self, admin_client):
        """PUT /api/issue/{invalid}/tags/{invalid} returns 400."""
        response = admin_client.put('/api/issue/invalid/tags/invalid')
        assert response.status_code == 400


class TestIssueShorts(BaseAPITest):
    """Tests for /api/issues/shorts endpoint."""

    def test_save_issue_shorts_with_auth(self, admin_client):
        """PUT /api/issues/shorts with auth processes request."""
        response = admin_client.put('/api/issues/shorts', data={
            'issue_id': BASIC_ISSUE_ID,
            'shorts': []
        })
        assert response.status_code == 200

    def test_contents_keep_the_saved_order(self, admin_client):
        """The issue and its shorts list return the contents in the order
        saved, which is the order in the magazine, even when the table's
        physical row order differs."""
        issue_id, = _rows(
            'SELECT issue_id FROM suomisf.issuecontent'
            ' WHERE shortstory_id IS NOT NULL GROUP BY issue_id'
            ' HAVING count(*) >= 3 ORDER BY issue_id LIMIT 1')[0]
        old = [r[0] for r in _rows(
            'SELECT shortstory_id FROM suomisf.issuecontent'
            ' WHERE issue_id = :i AND shortstory_id IS NOT NULL'
            ' ORDER BY id', i=issue_id)]
        wanted = list(reversed(old))
        try:
            admin_client.put('/api/issues/shorts', data={
                'issue_id': issue_id, 'shorts': wanted}).assert_success()
            # re-inserting the first item's row with its own id puts it
            # physically last (an UPDATE may stay in place, HOT)
            session = new_session()
            first = {'i': issue_id, 's': wanted[0]}
            row_id = session.execute(text(
                'DELETE FROM suomisf.issuecontent WHERE issue_id = :i'
                ' AND shortstory_id = :s RETURNING id'), first).scalar()
            session.execute(text(
                'INSERT INTO suomisf.issuecontent'
                ' (id, issue_id, shortstory_id) VALUES (:id, :i, :s)'),
                {**first, 'id': row_id})
            session.commit()
            session.close()
            issue = admin_client.get(f'/api/issues/{issue_id}').data
            assert [s['id'] for s in issue['stories']] == wanted
            shorts = admin_client.get(f'/api/issues/{issue_id}/shorts').data
            assert [s['id'] for s in shorts] == wanted
        finally:
            admin_client.put('/api/issues/shorts', data={
                'issue_id': issue_id, 'shorts': old})


class TestIssueArticles(BaseAPITest):
    """Tests for /api/issues/articles endpoint."""

    def test_save_issue_articles_with_auth(self, admin_client):
        """PUT /api/issues/articles with auth processes request."""
        response = admin_client.put('/api/issues/articles', data={
            'issue_id': BASIC_ISSUE_ID,
            'articles': []
        })
        assert response.status_code == 200


class TestIssueSizes(BaseAPITest):
    """Tests for GET /api/issues/sizes endpoint."""

    def test_issue_sizes_returns_list(self, api_client):
        """GET /api/issues/sizes should return 200.

        Also checks:
        - GET /api/issues/sizes returns list format.
        """
        response = api_client.get('/api/issues/sizes')
        response.assert_success()

        data = response.data
        if data is not None:
            assert isinstance(data, list), "Response should be a list"


class TestIssueCovers(BaseAPITest):
    """Tests for /api/issues/{id}/images endpoints."""

    def test_upload_cover_requires_file(self, admin_client):
        """POST /api/issues/{id}/images requires file."""
        url = f'/api/issues/{BASIC_ISSUE_ID}/images'
        response = admin_client.post(url)
        # Should return 400 for missing file
        assert response.status_code == 400

    def test_delete_cover_with_auth(self, admin_client):
        """DELETE /api/issues/{id}/images/{imageid} with auth processes."""
        url = f'/api/issues/{BASIC_ISSUE_ID}/images/1'
        response = admin_client.delete(url)
        assert response.status_code == 404
