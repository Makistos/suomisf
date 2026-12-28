"""
What the frontend relies on outside any one route: CORS, the answers
to a missing or bad token, the tokens themselves, how paths are
matched, static files and request bodies.

Pinned on Flask before the FastAPI migration, as a contract and not as
Flask's own bytes: status codes, `msg` texts and the headers a browser
needs. Where "Accepted differences" in
docs/superpowers/plans/2026-12-28-fastapi-migration.md allows two
answers, a test accepts both.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import jwt
import pytest

from tests.support.rawpath import get_raw
from tests.support.routes import AUTH_KINDS, frozen_routes, routes_matching

if TYPE_CHECKING:
    from flask.testing import FlaskClient
    from werkzeug.test import TestResponse

ROOT = Path(__file__).resolve().parents[2]
STATIC_FILE = ROOT / 'app' / 'static' / 'css' / 'suomisf.css'
ORIGIN = 'http://localhost:3000'
TEST_USER = ('Test User', 'testpassword123')
TEST_ADMIN = ('Test Admin', 'testadminpass123')
# An id nothing in the database has.
NOWHERE = 999999999

ACCESS_CLAIMS = {
    'csrf', 'exp', 'fresh', 'iat', 'jti', 'nbf', 'sub', 'type',
    'is_administrator', 'name', 'role',
}
LOGIN_KEYS = {'access_token', 'refresh_token', 'name', 'role', 'id'}


@dataclass(frozen=True)
class Login:
    """What /api/login answered."""
    id: int
    name: str
    role: str
    access_token: str
    refresh_token: str

    @property
    def headers(self) -> dict[str, str]:
        return {'Authorization': f'Bearer {self.access_token}'}

    @property
    def refresh_headers(self) -> dict[str, str]:
        # Both headers, as the frontend's refreshHeader() sends them.
        return {
            'Authorization': f'Bearer {self.refresh_token}',
            'X-CSRF-TOKEN': self.refresh_token,
        }


def _login(client: FlaskClient, who: tuple[str, str]) -> Login:
    response = client.post(
        '/api/login', json={'username': who[0], 'password': who[1]})
    assert response.status_code == 200, response.get_data(as_text=True)
    data = response.get_json()
    return Login(
        id=data['id'], name=data['name'], role=data['role'],
        access_token=data['access_token'],
        refresh_token=data['refresh_token'],
    )


@pytest.fixture(scope='module')
def user(client: FlaskClient) -> Login:
    """Test User, logged in once: a token lasts 15 minutes."""
    return _login(client, TEST_USER)


def _send(
    client: FlaskClient, method: str, path: str, **kwargs: Any
) -> TestResponse:
    return getattr(client, method.lower())(path, **kwargs)


def _msg(response: TestResponse) -> Any:
    """`msg` of the answer, whatever content type it is sent as."""
    return response.get_json(force=True)['msg']


def _claims(token: str) -> dict[str, Any]:
    return jwt.decode(token, options={'verify_signature': False})


def _with_other_signature(token: str) -> str:
    head, payload, signature = token.split('.')
    # The first character: all six of its bits belong to the signature.
    first = 'A' if signature[0] != 'A' else 'B'
    return '.'.join([head, payload, first + signature[1:]])


def _signed_again(token: str, **claims: Any) -> str:
    """The token with some claims replaced, signed with the app's own
    key: only the claims make it differ from a real one."""
    # Where the key lives moves with the migration; mint_token (Task 5
    # of the plan) takes this over.
    from app import app as flask_app

    payload = _claims(token)
    payload.update(claims)
    return jwt.encode(
        payload, flask_app.config['JWT_SECRET_KEY'], algorithm='HS256')


def _list(header: str | None) -> set[str]:
    return {item.strip().lower() for item in (header or '').split(',')}


# --- CORS: the frontend is on another origin in every environment ---

def test_preflight_allows_the_frontends_headers(client: FlaskClient) -> None:
    response = client.options('/api/works', headers={
        'Origin': ORIGIN,
        'Access-Control-Request-Method': 'PUT',
        'Access-Control-Request-Headers':
            'authorization, content-type, x-csrf-token',
    })

    assert response.status_code == 200
    assert response.headers['Access-Control-Allow-Origin'] in ('*', ORIGIN)
    headers = _list(response.headers.get('Access-Control-Allow-Headers'))
    assert '*' in headers or headers >= {
        'authorization', 'content-type', 'x-csrf-token'}
    methods = _list(response.headers.get('Access-Control-Allow-Methods'))
    assert '*' in methods or 'put' in methods


def test_get_with_origin_has_allow_origin(client: FlaskClient) -> None:
    response = client.get('/api/countries', headers={'Origin': ORIGIN})

    assert response.status_code == 200
    assert response.headers['Access-Control-Allow-Origin'] in ('*', ORIGIN)


@pytest.mark.parametrize('status,method,path,as_user', [
    (401, 'GET', '/api/me', False),
    (403, 'GET', '/api/feedback', True),
    (404, 'GET', '/api/nothing_here', False),
    (405, 'DELETE', '/api/countries', False),
])
def test_error_answers_have_allow_origin(
    client: FlaskClient, user: Login, status: int, method: str, path: str,
    as_user: bool,
) -> None:
    # Without the header a browser hides the answer from the page,
    # which then cannot tell an expired token from a network failure.
    headers = {'Origin': ORIGIN, **(user.headers if as_user else {})}

    response = _send(client, method, path, headers=headers)

    assert response.status_code == status
    assert response.headers['Access-Control-Allow-Origin'] in ('*', ORIGIN)


# --- Token errors ---

# (method, path, Authorization or None, status, msg). {access},
# {refresh}, {wrong_signature} and {expired} stand for Test User's
# tokens.
JWT_ERRORS = {
    'no header': (
        'GET', '/api/me', None, 401, 'Missing Authorization Header'),
    'not Bearer': (
        'GET', '/api/me', 'Basic abc', 401,
        "Missing 'Bearer' type in 'Authorization' header. Expected "
        "'Authorization: Bearer <JWT>'"),
    'Bearer alone': (
        'GET', '/api/me', 'Bearer', 422,
        "Bad Authorization header. Expected 'Authorization: Bearer <JWT>'"),
    'not a token': (
        'GET', '/api/me', 'Bearer abc', 422, 'Not enough segments'),
    'wrong signature': (
        'GET', '/api/me', 'Bearer {wrong_signature}', 422,
        'Signature verification failed'),
    # The frontend refreshes its token on exactly this status and text.
    'expired': (
        'GET', '/api/me', 'Bearer {expired}', 401, 'Token has expired'),
    'refresh token on a normal route': (
        'GET', '/api/me', 'Bearer {refresh}', 422,
        'Only non-refresh tokens are allowed'),
    'access token on the refresh route': (
        'POST', '/api/refresh', 'Bearer {access}', 422,
        'Only refresh tokens are allowed'),
}


@pytest.mark.parametrize('case', list(JWT_ERRORS))
def test_jwt_error_answers(
    client: FlaskClient, user: Login, case: str
) -> None:
    method, path, authorization, status, msg = JWT_ERRORS[case]
    headers = {}
    if authorization is not None:
        headers['Authorization'] = authorization.format(
            access=user.access_token,
            refresh=user.refresh_token,
            wrong_signature=_with_other_signature(user.access_token),
            expired=_signed_again(
                user.access_token, exp=int(time.time()) - 10),
        )

    response = _send(client, method, path, headers=headers)

    assert response.status_code == status
    assert _msg(response) == msg


# One request per auth kind that needs a token; no route is written by
# a request without one.
NO_TOKEN = {
    'login': ('GET', '/api/me'),
    'refresh': ('POST', '/api/refresh'),
    'admin': ('GET', '/api/feedback'),
    'self': ('GET', '/api/user/1/work/1/ownership'),
    'owner': ('GET', '/api/edition/1/antikvaari/prices'),
    'author': ('PUT', '/api/antikvaari/prices/1'),
    'inline': ('PUT', '/api/editions/1/shorts'),
}


@pytest.mark.parametrize('kind', list(NO_TOKEN))
def test_every_auth_kind_answers_401_with_msg(
    client: FlaskClient, kind: str
) -> None:
    method, path = NO_TOKEN[kind]
    kinds = {
        route.auth for route in routes_matching(path, frozen_routes())
        if method in route.methods
    }
    assert kinds == {kind}, 'the request no longer stands for its kind'

    response = _send(client, method, path)

    assert response.status_code == 401
    # The frontend calls msg.includes() on every 401.
    assert isinstance(_msg(response), str)


def test_every_auth_kind_that_needs_a_token_has_a_case() -> None:
    assert set(NO_TOKEN) == set(AUTH_KINDS) - {'public', 'optional'}


@pytest.mark.parametrize('method,path,msg', [
    ('GET', '/api/feedback', 'Toiminto vaatii ylläpitäjän oikeudet'),
    ('GET', '/api/user/{other}/work/1/ownership',
     'Toiminto on sallittu vain omille tiedoille'),
    ('GET', f'/api/edition/{NOWHERE}/antikvaari/prices',
     'Toiminto vaatii ylläpitäjän oikeudet tai painoksen omistuksen'),
    ('PUT', f'/api/antikvaari/prices/{NOWHERE}',
     'Toiminto vaatii ylläpitäjän oikeudet tai hinnan lisänneen '
     'käyttäjän oikeudet'),
], ids=['admin', 'own data', 'edition owner', 'price author'])
def test_forbidden_messages(
    client: FlaskClient, user: Login, method: str, path: str, msg: str
) -> None:
    path = path.format(other=user.id + 1)

    response = _send(client, method, path, headers=user.headers)

    assert response.status_code == 403
    assert _msg(response) == msg


# --- Tokens ---

def test_access_token_claims_and_lifetime(user: Login) -> None:
    claims = _claims(user.access_token)

    assert jwt.get_unverified_header(user.access_token)['alg'] == 'HS256'
    assert set(claims) == ACCESS_CLAIMS
    assert claims['sub'] == str(user.id)
    assert claims['type'] == 'access'
    assert claims['exp'] - claims['iat'] == 900
    assert claims['name'] == 'Test User'
    assert claims['role'] == 'user'
    assert claims['is_administrator'] is False


def test_refresh_token_lifetime(user: Login) -> None:
    claims = _claims(user.refresh_token)

    assert claims['type'] == 'refresh'
    assert claims['exp'] - claims['iat'] == 30 * 24 * 60 * 60


def test_login_answer_keys(client: FlaskClient) -> None:
    response = client.post('/api/login', json={
        'username': TEST_USER[0], 'password': TEST_USER[1]})

    assert response.status_code == 200
    data = response.get_json()
    assert set(data) == LOGIN_KEYS
    assert (data['name'], data['role']) == ('Test User', 'user')
    assert isinstance(data['id'], int)


def test_admin_login_marks_the_token(client: FlaskClient) -> None:
    admin = _login(client, TEST_ADMIN)

    assert admin.role == 'admin'
    assert _claims(admin.access_token)['is_administrator'] is True


def test_refresh_answers_with_new_tokens(
    client: FlaskClient, user: Login
) -> None:
    response = client.post(
        '/api/refresh', json={'username': user.name},
        headers=user.refresh_headers)

    assert response.status_code == 200
    data = response.get_json()
    assert set(data) == LOGIN_KEYS
    assert (data['id'], data['name'], data['role']) == (
        user.id, 'Test User', 'user')
    assert _claims(data['refresh_token'])['type'] == 'refresh'
    me = client.get('/api/me', headers={
        'Authorization': f'Bearer {data["access_token"]}'})
    assert me.status_code == 200
    assert me.get_json()['name'] == 'Test User'


def test_refresh_gives_tokens_of_the_tokens_user(
    client: FlaskClient, user: Login
) -> None:
    # The body has to name a user, but the refresh token decides whose
    # tokens come back: naming an admin makes nobody an admin.
    response = client.post(
        '/api/refresh', json={'username': TEST_ADMIN[0]},
        headers=user.refresh_headers)

    assert response.status_code == 200
    data = response.get_json()
    assert (data['id'], data['name'], data['role']) == (
        user.id, 'Test User', 'user')
    claims = _claims(data['access_token'])
    assert claims['sub'] == str(user.id)
    assert claims['is_administrator'] is False


def test_refresh_without_username_is_401(
    client: FlaskClient, user: Login
) -> None:
    response = client.post(
        '/api/refresh', json={}, headers=user.refresh_headers)

    assert response.status_code == 401
    assert _msg(response) == 'api_login: Virheelliset parametrit.'


# --- Routing ---

def test_unknown_path_is_404(client: FlaskClient) -> None:
    assert client.get('/api/nothing_here').status_code == 404


def test_wrong_method_is_405(client: FlaskClient) -> None:
    assert client.delete('/api/countries').status_code == 405


def test_extra_trailing_slash_is_404(client: FlaskClient) -> None:
    # No redirect to /api/works either.
    assert client.get('/api/works/').status_code == 404


def test_roles_with_and_without_slash(client: FlaskClient) -> None:
    with_slash = client.get('/api/roles/')
    without = client.get('/api/roles', follow_redirects=True)

    assert with_slash.status_code == 200
    assert without.status_code == 200
    assert with_slash.get_json()
    assert without.get_json() == with_slash.get_json()


def test_head_on_a_get_route(client: FlaskClient) -> None:
    response = client.head('/api/countries')

    assert response.status_code == 200
    assert response.get_data() == b''


def test_doubled_slash_in_api_path(client: FlaskClient) -> None:
    response = client.get('/api//countries', follow_redirects=True)

    assert response.status_code == 200
    assert response.get_json() == client.get('/api/countries').get_json()


@pytest.mark.parametrize('path', [
    '/api/filter/countries/itä',
    '/api/filter/countries/it%C3%A4',
])
def test_non_ascii_path_parameter(client: FlaskClient, path: str) -> None:
    response = client.get(path)

    assert response.status_code == 200
    assert [country['name'] for country in response.get_json()] == [
        'Itävalta']


def test_static_segment_wins_over_parameter(client: FlaskClient) -> None:
    # /api/issues/<issueid> and /api/tags/<tag_id> take any text, and
    # answer 400 to text that is not a number.
    sizes = client.get('/api/issues/sizes')
    assert sizes.status_code == 200
    assert 'mm_width' in sizes.get_json()[0]

    types = client.get('/api/tags/types')
    assert types.status_code == 200
    assert set(types.get_json()[0]) == {'id', 'name'}

    # Admins only, where the tag itself is public.
    assert client.get('/api/tags/similar').status_code == 401


def test_person_awards_numeric_and_text_id(client: FlaskClient) -> None:
    # Two routes share the path: api_awards takes numbers, api_people
    # the rest. Robert Heinlein has awards.
    numeric = client.get('/api/people/1943/awarded')
    assert numeric.status_code == 200
    assert numeric.get_json()

    text = client.get('/api/people/abc/awarded')
    assert text.status_code == 400
    assert text.get_json() == {'msg': 'Virheellinen tunniste abc.'}


def test_tag_import_path_is_not_taken_by_the_tag_route(
    client: FlaskClient,
) -> None:
    # /api/work/<workid>/tags/<tagid> fits the path too, but has only
    # PUT and DELETE: 405 here would mean it took the request from
    # Kirjasampo's import route.
    assert client.post('/api/work/1/tags/import').status_code == 401


# --- Static files ---

def test_static_file_is_served(client: FlaskClient) -> None:
    response = client.get('/static/css/suomisf.css')

    assert response.status_code == 200
    assert response.get_data() == STATIC_FILE.read_bytes()
    assert response.headers['Content-Type'].startswith('text/css')


def test_static_file_with_doubled_slash(client: FlaskClient) -> None:
    response = get_raw(client, '//static/css/suomisf.css')

    assert response.status_code == 200
    assert response.get_data() == STATIC_FILE.read_bytes()


@pytest.mark.parametrize('path', [
    '/static/css/none.css',
    # app/__init__.py exists, one and two folders up.
    '/static/../__init__.py',
    '/static/css/../../__init__.py',
])
def test_static_missing_and_traversal_are_404(
    client: FlaskClient, path: str
) -> None:
    assert get_raw(client, path).status_code == 404


# --- Bodies ---

def test_login_without_json_content_type_is_415(client: FlaskClient) -> None:
    response = client.post(
        '/api/login', data='username=a&password=b',
        content_type='application/x-www-form-urlencoded')

    assert response.status_code == 415


def test_login_with_broken_json_is_400(client: FlaskClient) -> None:
    response = client.post(
        '/api/login', data='{"username": ',
        content_type='application/json')

    assert response.status_code == 400


@pytest.mark.parametrize('method,path,status', [
    ('GET', '/api/countries', 200),
    ('GET', f'/api/works/{NOWHERE}', 404),
    ('GET', '/api/me', 401),
], ids=['a list', 'an error of a handler', 'a token error'])
def test_json_answers_are_application_json(
    client: FlaskClient, method: str, path: str, status: int
) -> None:
    response = _send(client, method, path)

    assert response.status_code == status
    content_type = response.headers['Content-Type'].split(';')[0]
    assert content_type == 'application/json'
