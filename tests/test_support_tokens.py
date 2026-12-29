"""
tests/support/tokens.py: a token minted without the web framework is
one the application takes for its own
(docs/superpowers/plans/2026-12-28-fastapi-migration.md, Task 5).
"""
from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING, Any

import jwt
import pytest

from app.orm_decl import User
from app.route_helpers import new_session
from tests.support.tokens import Kind, app_claims, mint_token

if TYPE_CHECKING:
    from flask.testing import FlaskClient

TEST_USER = ('Test User', 'testpassword123')
TEST_ADMIN_NAME = 'Test Admin'
# A route only an admin may read.
ADMIN_ROUTE = '/api/feedback'


def _bearer(token: str) -> dict[str, str]:
    return {'Authorization': f'Bearer {token}'}


def _claims(token: str) -> dict[str, Any]:
    return jwt.decode(token, options={'verify_signature': False})


@pytest.fixture(scope='module')
def login_answer(client: FlaskClient) -> dict[str, Any]:
    """What /api/login answers Test User: the tokens to compare with."""
    response = client.post('/api/login', json={
        'username': TEST_USER[0], 'password': TEST_USER[1]})
    assert response.status_code == 200, response.get_data(as_text=True)
    answer: dict[str, Any] = response.get_json()
    return answer


@pytest.fixture(scope='module')
def admin_id(client: FlaskClient) -> int:
    with new_session() as session:
        found: int = session.query(User.id).filter(
            User.name == TEST_ADMIN_NAME).scalar()
    return found


def test_minted_token_is_accepted(
    client: FlaskClient, admin_id: int
) -> None:
    token = mint_token(
        admin_id, claims=app_claims(TEST_ADMIN_NAME, admin=True))

    response = client.get(ADMIN_ROUTE, headers=_bearer(token))

    assert response.status_code == 200, response.get_data(as_text=True)


def test_minted_token_of_a_user_is_no_admins(
    client: FlaskClient, login_answer: dict[str, Any]
) -> None:
    # The other half of the test above: it was the claims that let
    # the admin in, not the route that lets everybody in.
    token = mint_token(login_answer['id'], claims=app_claims(TEST_USER[0]))

    response = client.get(ADMIN_ROUTE, headers=_bearer(token))

    assert response.status_code == 403


@pytest.mark.parametrize('kind', ['access', 'refresh'])
def test_minted_token_has_the_apps_claims(
    login_answer: dict[str, Any], kind: Kind
) -> None:
    real = login_answer[f'{kind}_token']
    minted = mint_token(
        login_answer['id'], kind=kind, claims=app_claims(TEST_USER[0]))

    ours, theirs = _claims(minted), _claims(real)
    assert jwt.get_unverified_header(minted) == (
        jwt.get_unverified_header(real))
    assert set(ours) == set(theirs)
    assert {name: type(value) for name, value in ours.items()} == (
        {name: type(value) for name, value in theirs.items()})
    assert ours['exp'] - ours['iat'] == theirs['exp'] - theirs['iat']
    # Everything but the times and the two random ids is the same.
    varying = {'iat', 'nbf', 'exp', 'jti', 'csrf'}
    assert {name: value for name, value in ours.items()
            if name not in varying} == (
        {name: value for name, value in theirs.items()
         if name not in varying})


def test_without_claims_only_the_librarys_are_written() -> None:
    claims = _claims(mint_token(7))

    assert set(claims) == {
        'csrf', 'exp', 'fresh', 'iat', 'jti', 'nbf', 'sub', 'type'}
    # A number would be refused: the subject of a token is text.
    assert claims['sub'] == '7'


def test_claims_reach_the_handler(client: FlaskClient) -> None:
    token = mint_token(7, claims=app_claims('Somebody', admin=True))

    response = client.get('/api/me', headers=_bearer(token))

    # /api/me takes the name and the admin flag from the token.
    assert response.status_code == 200, response.get_data(as_text=True)
    answer = response.get_json()
    assert (answer['name'], answer['is_admin']) == ('Somebody', True)


def test_a_claim_given_replaces_the_one_written() -> None:
    claims = _claims(mint_token(7, claims={'fresh': True, 'more': 'x'}))

    assert claims['fresh'] is True
    assert claims['more'] == 'x'


def test_minted_expired_token_is_refused(client: FlaskClient) -> None:
    token = mint_token(7, expires_delta=timedelta(seconds=-10))

    response = client.get('/api/me', headers=_bearer(token))

    # The status and text on which the frontend renews its token.
    assert response.status_code == 401
    assert response.get_json(force=True)['msg'] == 'Token has expired'


def test_minted_refresh_token_is_taken_by_the_refresh_route(
    client: FlaskClient, login_answer: dict[str, Any]
) -> None:
    token = mint_token(
        login_answer['id'], kind='refresh',
        claims=app_claims(TEST_USER[0]))

    response = client.post(
        '/api/refresh', json={'username': TEST_USER[0]},
        headers=_bearer(token))

    assert response.status_code == 200, response.get_data(as_text=True)
    answer = response.get_json()
    assert (answer['id'], answer['name'], answer['role']) == (
        login_answer['id'], TEST_USER[0], 'user')


def test_minted_refresh_token_is_no_access_token(
    client: FlaskClient,
) -> None:
    token = mint_token(7, kind='refresh')

    response = client.get('/api/me', headers=_bearer(token))

    assert response.status_code == 422
    assert response.get_json(force=True)['msg'] == (
        'Only non-refresh tokens are allowed')
