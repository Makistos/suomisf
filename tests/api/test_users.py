"""
SuomiSF API User Tests

Tests for user endpoints including user stats/genres.

Note: Run tests/scripts/setup_test_db.py before running these tests.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Iterator
from urllib.parse import quote

import pytest
from sqlalchemy import select

from app.orm_decl import Genre, User, UserWork, WorkGenre
from app.route_helpers import new_session

from .base_test import BaseAPITest
from .test_works import TEST_ADMIN_NAME, TEST_ADMIN_PASSWORD

if TYPE_CHECKING:
    from flask import Flask
    from flask.testing import FlaskClient
    from werkzeug.test import TestResponse

TEST_USER_NAME = 'Test User'
# An id no user has.
NOWHERE = 999999999


# -------------------------------------------------------------------
# Shared fixtures
# -------------------------------------------------------------------

@pytest.fixture
def admin_client(api_client):
    """Get an API client logged in as admin."""
    api_client.login(TEST_ADMIN_NAME, TEST_ADMIN_PASSWORD)
    return api_client


@pytest.fixture
def valid_user_id(api_client):
    """Get a valid user ID from the users list."""
    response = api_client.get('/api/users')
    if response.status_code == 200 and response.data:
        return response.data[0]['id']
    pytest.skip('No users found in database')


# -------------------------------------------------------------------
# User List Tests
# -------------------------------------------------------------------

class TestUserList(BaseAPITest):
    """Tests for GET /api/users endpoint."""

    def test_users_list_has_required_fields(self, api_client):
        """GET /api/users should return 200.

        Also checks:
        - GET /api/users returns list format.
        - Users in list have required fields.
        """
        response = api_client.get('/api/users')
        response.assert_success()

        data = response.data
        assert isinstance(data, list), \
            "Response should be a list"

        if response.data and len(response.data) > 0:
            user = response.data[0]
            assert 'id' in user, "User missing 'id'"
            assert 'name' in user, "User missing 'name'"

    def test_users_list_has_stats_and_no_email(self, api_client):
        """The list shows each user's collection and reading counts and
        whether they are an admin, but not their email address."""
        response = api_client.get('/api/users')
        response.assert_success()
        assert response.data, 'No users'
        for user in response.data:
            assert set(user) == {'id', 'name', 'is_admin', 'owned',
                                 'wishlist', 'read'}
            assert isinstance(user['is_admin'], bool)
            for key in ('owned', 'wishlist', 'read'):
                assert isinstance(user[key], int) and user[key] >= 0
        admin = next(u for u in response.data
                      if u['name'] == TEST_ADMIN_NAME)
        assert admin['is_admin'] is True


# -------------------------------------------------------------------
# User Get Tests
# -------------------------------------------------------------------

class TestUserGet(BaseAPITest):
    """Tests for GET /api/users/{id} endpoint."""

    def test_user_get_has_fields(self, api_client, valid_user_id):
        """GET /api/users/{id} should return 200.

        Also checks:
        - User response has required fields.
        """
        response = api_client.get(
            f'/api/users/{valid_user_id}')
        response.assert_success()

        data = response.data
        assert 'id' in data, "User missing 'id'"
        assert 'name' in data, "User missing 'name'"


# -------------------------------------------------------------------
# User Stats Genres Tests
# -------------------------------------------------------------------

class TestUserStatsGenres(BaseAPITest):
    """Tests for GET /api/users/{id}/stats/genres endpoint.

    Returns genre counts for books owned by the user.
    Each genre entry has: id, name, abbr, count.
    """

    def test_user_genres_returns_200(
            self, api_client, valid_user_id):
        """GET /api/users/{id}/stats/genres returns 200."""
        url = f'/api/users/{valid_user_id}/stats/genres'
        response = api_client.get(url)
        response.assert_success()

    def test_user_genres_returns_list(
            self, api_client, valid_user_id):
        """GET /api/users/{id}/stats/genres returns list."""
        url = f'/api/users/{valid_user_id}/stats/genres'
        response = api_client.get(url)
        response.assert_success()

        data = response.data
        assert isinstance(data, list), \
            "Response should be a list"

    def test_user_genres_item_has_fields(
            self, api_client, valid_user_id):
        """Genre items have required fields."""
        url = f'/api/users/{valid_user_id}/stats/genres'
        response = api_client.get(url)
        response.assert_success()

        if response.data and len(response.data) > 0:
            genre = response.data[0]
            assert 'id' in genre, \
                "Genre missing 'id'"
            assert 'name' in genre, \
                "Genre missing 'name'"
            assert 'abbr' in genre, \
                "Genre missing 'abbr'"
            assert 'count' in genre, \
                "Genre missing 'count'"

    def test_user_genres_count_is_positive(
            self, api_client, valid_user_id):
        """Genre counts should be positive integers."""
        url = f'/api/users/{valid_user_id}/stats/genres'
        response = api_client.get(url)
        response.assert_success()

        if response.data and len(response.data) > 0:
            for genre in response.data:
                assert isinstance(genre['count'], int), \
                    "Count should be an integer"
                assert genre['count'] > 0, \
                    "Count should be positive"

    def test_user_genres_nonexistent_user(
            self, api_client):
        """GET genres for non-existent user returns
        200 with empty list."""
        url = '/api/users/999999999/stats/genres'
        response = api_client.get(url)
        response.assert_success()

        data = response.data
        assert isinstance(data, list), \
            "Response should be a list"
        assert len(data) == 0, \
            "Non-existent user should have no genres"

    def test_user_genres_invalid_id(self, api_client):
        """GET genres with invalid user ID returns 400."""
        url = '/api/users/invalid/stats/genres'
        response = api_client.get(url)
        assert response.status_code == 400

    def test_user_genres_sql_injection_payload_returns_400(
            self, api_client):
        """A SQL-injection-shaped userid is rejected as an invalid id,
        not executed. Regression test for the raw string-concatenated
        SQL that used to build this query."""
        url = f"/api/users/{quote('1 OR 1=1')}/stats/genres"
        response = api_client.get(url)
        assert response.status_code == 400


# -------------------------------------------------------------------
# User Stats Read-Genres Tests
# -------------------------------------------------------------------

@dataclass(frozen=True)
class UnreadWork:
    """A work Test User has not marked read, and the work's genres as
    the route lists them, without the count."""
    user_id: int
    work_id: int
    genres: tuple[dict[str, Any], ...]

    def mark_read(self) -> None:
        session = new_session()
        try:
            session.add(UserWork(user_id=self.user_id, work_id=self.work_id))
            session.commit()
        finally:
            session.close()

    def unmark(self) -> None:
        session = new_session()
        try:
            session.query(UserWork).filter_by(
                user_id=self.user_id, work_id=self.work_id).delete()
            session.commit()
        finally:
            session.close()


@pytest.fixture
def unread_work(app: Flask) -> Iterator[UnreadWork]:
    """A work with a genre that Test User has not marked read. If the
    test marks it, the mark is gone again afterwards."""
    session = new_session()
    try:
        user_id = session.query(User.id).filter_by(
            name=TEST_USER_NAME).scalar()
        read = select(UserWork.work_id).where(UserWork.user_id == user_id)
        work_id = session.query(WorkGenre.work_id).filter(
            WorkGenre.work_id.notin_(read)
        ).order_by(WorkGenre.work_id).limit(1).scalar()
        assert work_id, 'the test database has no unread work with a genre'
        genres = tuple(
            {'id': genre.id, 'abbr': genre.abbr, 'name': genre.name}
            for genre in session.query(Genre).join(
                WorkGenre, WorkGenre.genre_id == Genre.id
            ).filter(WorkGenre.work_id == work_id))
    finally:
        session.close()
    work = UnreadWork(user_id=user_id, work_id=work_id, genres=genres)
    yield work
    work.unmark()


def _read_genres(response: TestResponse) -> dict[int, dict[str, Any]]:
    """The route's answer by genre id."""
    assert response.status_code == 200, response.get_data(as_text=True)
    genres = response.get_json()
    assert all(
        set(genre) == {'id', 'abbr', 'name', 'count'} for genre in genres)
    return {genre['id']: genre for genre in genres}


class TestUserStatsReadGenres(BaseAPITest):
    """Tests for GET /api/users/{id}/stats/read-genres endpoint.

    Genre counts of the works the user has marked read (userwork),
    whether the user owns them or not. Each entry has: id, abbr,
    name, count.
    """

    def test_read_work_is_counted_in_each_of_its_genres(
        self, client: FlaskClient, unread_work: UnreadWork
    ) -> None:
        url = f'/api/users/{unread_work.user_id}/stats/read-genres'
        before = _read_genres(client.get(url))

        unread_work.mark_read()
        after = _read_genres(client.get(url))

        assert unread_work.genres
        for genre in unread_work.genres:
            earlier = before.pop(genre['id'], {'count': 0})
            assert after.pop(genre['id']) == {
                **genre, 'count': earlier['count'] + 1}
        # The other genres are as they were.
        assert after == before

    def test_unknown_user_has_an_empty_list(
        self, client: FlaskClient
    ) -> None:
        response = client.get(f'/api/users/{NOWHERE}/stats/read-genres')

        assert _read_genres(response) == {}
        assert response.get_json() == []


# -------------------------------------------------------------------
# GET /api/me Tests
# -------------------------------------------------------------------

class TestGetMe(BaseAPITest):
    """Tests for GET /api/me endpoint.

    Returns the current user's name and admin status from the JWT
    token. Requires a valid Bearer token.
    """

    def test_me_returns_name_and_is_admin(self, admin_client):
        """GET /api/me returns 200 for authenticated user.

        Also checks:
        - GET /api/me response has 'name' and 'is_admin' fields.
        - GET /api/me for admin returns is_admin=true.
        - GET /api/me returns the correct username.
        """
        response = admin_client.get('/api/me')
        response.assert_success()

        data = response.data
        assert 'name' in data, "Response missing 'name'"
        assert 'is_admin' in data, "Response missing 'is_admin'"

        assert data['is_admin'] is True, \
            "Admin user should have is_admin=True"

        assert data['name'] == TEST_ADMIN_NAME, \
            f"Expected name '{TEST_ADMIN_NAME}', got '{data['name']}'"

    def test_me_returns_401_without_token(
            self, api_client):
        """GET /api/me without token returns 401."""
        response = api_client.get('/api/me')
        assert response.status_code == 401
