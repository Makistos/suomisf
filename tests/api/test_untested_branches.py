"""
Branches of 36 views that no test ran before the FastAPI migration
(docs/superpowers/plans/2026-12-28-fastapi-migration.md, Task 4):
text where an id belongs, a filter pattern of one letter, a body that
is no JSON, and requests that end in an exception nothing catches.

Each case pins the status and the `msg` Flask answers today. The
views read the path and the body themselves, so a port has to keep
these answers: a framework that checks the request first would say
404 or 422 instead.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

import pytest

from tests.support.stubs import patch_in_route_modules

if TYPE_CHECKING:
    from flask.testing import FlaskClient
    from werkzeug.test import TestResponse

TEST_ADMIN = ('Test Admin', 'testadminpass123')
TEST_USER = ('Test User', 'testpassword123')
# An id nothing in the database has. Where it stands in a path below,
# the request is refused, or fails, before anything is written.
NOWHERE = 999999999
BROKEN_JSON = '{"data": '
NOT_UTF8 = b'\xff'
# '²': str.isdigit() says yes, int() says no.
SUPERSCRIPT_TWO = '%C2%B2'

# Whose token a request carries: nobody's, Test Admin's, Test User's.
Who = Literal['', 'admin', 'user']


@dataclass(frozen=True)
class Call:
    """A request."""
    method: str
    path: str
    who: Who = field(default='', kw_only=True)
    # Sent as it is, labelled application/json.
    body: str | bytes | None = field(default=None, kw_only=True)

    @property
    def name(self) -> str:
        body = '' if self.body is None else f' body={self.body!r}'
        return f'{self.method} {self.path}{body}'


@dataclass(frozen=True)
class Refused(Call):
    """A request and the message of the 400 it gets."""
    msg: str


@dataclass(frozen=True)
class Unhandled(Call):
    """A request and the exception it ends in."""
    error: type[Exception]


@dataclass(frozen=True)
class Logins:
    """Test Admin and Test User, logged in."""
    admin: dict[str, str]
    user: dict[str, str]
    user_id: int

    def headers(self, who: Who) -> dict[str, str]:
        return {'admin': self.admin, 'user': self.user}.get(who, {})


def _login(client: FlaskClient, who: tuple[str, str]) -> tuple[str, int]:
    response = client.post(
        '/api/login', json={'username': who[0], 'password': who[1]})
    assert response.status_code == 200, response.get_data(as_text=True)
    answer = response.get_json()
    return answer['access_token'], answer['id']


@pytest.fixture(scope='module')
def logins(client: FlaskClient) -> Logins:
    admin_token, _ = _login(client, TEST_ADMIN)
    user_token, user_id = _login(client, TEST_USER)
    return Logins(
        admin={'Authorization': f'Bearer {admin_token}'},
        user={'Authorization': f'Bearer {user_token}'},
        user_id=user_id,
    )


def _send(
    client: FlaskClient, logins: Logins, case: Call
) -> TestResponse:
    send = getattr(client, case.method.lower())
    if case.body is None:
        return send(case.path, headers=logins.headers(case.who))
    return send(
        case.path, headers=logins.headers(case.who), data=case.body,
        content_type='application/json')


def _msg(response: TestResponse, status: int = 400) -> str:
    assert response.status_code == status, response.get_data(as_text=True)
    assert response.headers['Content-Type'] == 'application/json'
    body = response.get_json()
    assert set(body) == {'msg'}
    message: str = body['msg']
    return message


# ---------------------------------------------------------------------------
# Text where an id belongs
# ---------------------------------------------------------------------------

TEXT_IDS = [
    Refused('GET', '/api/editions/abc/work',
            'Virheellinen painos tunniste: abc.'),
    Refused('GET', '/api/filter/alias/abc', 'Virheellinen tunniste: abc.'),
    Refused('GET', '/api/latest/covers/abc',
            'api_latestcovers: Virheellinen maara abc.'),
    Refused('GET', '/api/person/abc/changes', 'Virheellinen tunniste: abc.'),
    Refused('GET', '/api/work/abc/changes', 'Virheellinen tunniste: abc.'),
    Refused('DELETE', '/api/changes/abc', 'Virheellinen tunniste: abc.',
            who='admin'),
    Refused('GET', '/api/editions/abc',
            'api_getedition: Virheellinen tunniste abc.'),
    Refused('POST', '/api/editions/abc/copy', 'Virheellinen tunniste abc.',
            who='admin'),
    Refused('DELETE', '/api/issues/abc',
            'api_deleteissue: Virheellinen tunniste abc.', who='admin'),
    Refused('POST', '/api/issues/abc/contributors',
            'api_updateissuecontributors: Virheellinen tunniste abc.',
            who='admin'),
    Refused('PUT', '/api/issues/abc/contributors',
            'api_updateissuecontributors: Virheellinen tunniste abc.',
            who='admin'),
    Refused('DELETE', '/api/magazines/abc', 'Virheellinen tunniste abc.',
            who='admin'),
    Refused('DELETE', '/api/people/abc', 'Virheellinen tunniste abc.',
            who='admin'),
    Refused('GET', '/api/people/abc/articles', 'Virheellinen tunniste abc.'),
    Refused('GET', '/api/people/abc/issue-contributions',
            'Virheellinen tunniste abc.'),
    Refused('GET', '/api/people/abc/chiefeditor',
            'Virheellinen tunniste abc.'),
    Refused('GET', '/api/people/abc/shorts', 'Virheellinen tunniste abc.'),
    Refused('DELETE', '/api/publishers/abc', 'Virheellinen tunniste abc.',
            who='admin'),
    Refused('DELETE', '/api/pubseries/abc', 'Virheellinen tunniste abc.',
            who='admin'),
    Refused('GET', '/api/shorts/abc',
            'api_GetShort: Virheellinen tunniste abc.'),
    Refused('DELETE', '/api/shorts/abc', 'Virheellinen tunniste',
            who='admin'),
    Refused('DELETE', '/api/tags/abc', 'Virheellinen tunniste',
            who='admin'),
    Refused('GET', '/api/works/abc', 'Virheellinen tunniste: abc.'),
    Refused('DELETE', '/api/works/abc', 'Virheellinen tunniste: abc.',
            who='admin'),
    Refused('GET', '/api/works/abc/awards', 'Virheellinen tunniste: abc.'),
    Refused('GET', '/api/works/shorts/abc', 'Virheellinen tunniste: abc.'),
    Refused('GET', '/api/worksbyauthor/abc', 'Virheellinen tunniste: abc.'),
    # The helper that checks these two names another route in its
    # message.
    Refused('GET', '/api/works/read/abc',
            'api_deleteowner: Virheellinen kayttajatunnus abc.'),
    Refused('GET', '/api/works/read/0',
            'api_deleteowner: Virheellinen kayttajatunnus 0.'),
]


@pytest.mark.parametrize('case', TEXT_IDS, ids=lambda case: case.name)
def test_text_where_an_id_belongs_is_400(
    client: FlaskClient, logins: Logins, case: Refused
) -> None:
    assert _msg(_send(client, logins, case)) == case.msg


@pytest.mark.parametrize('work_id', ['abc', '0'])
def test_unread_with_a_bad_work_id_is_400(
    client: FlaskClient, logins: Logins, work_id: str
) -> None:
    response = client.delete(
        f'/api/works/{work_id}/read/{logins.user_id}',
        headers=logins.user)

    assert _msg(response) == (
        f'api_deleteowner: Virheellinen teosid {work_id}.')


def test_unread_with_a_bad_user_id_is_400(
    client: FlaskClient, logins: Logins
) -> None:
    # As an admin: for anybody else the path's user id has to be
    # their own, and they get 403 before the view looks at it.
    response = client.delete(
        f'/api/works/{NOWHERE}/read/abc', headers=logins.admin)

    assert _msg(response) == (
        'api_deleteowner: Virheellinen kayttajatunnus abc.')


# ---------------------------------------------------------------------------
# A filter pattern of one letter
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('what', ['languages', 'countries', 'tags'])
def test_filter_pattern_of_one_letter_is_400(
    client: FlaskClient, what: str
) -> None:
    response = client.get(f'/api/filter/{what}/s')

    assert _msg(response) == 'Liian lyhyt hakuehto'


# ---------------------------------------------------------------------------
# A body that is no JSON
# ---------------------------------------------------------------------------

NO_JSON = [
    Refused(method, path, msg, who='admin', body=body)
    for method, path, msg in [
        ('POST', f'/api/issues/{NOWHERE}/contributors',
         'Virheelliset parametrit.'),
        ('PUT', f'/api/issues/{NOWHERE}/contributors',
         'Virheelliset parametrit.'),
        ('POST', '/api/pubseries', 'Virheelliset parametrit.'),
        ('PUT', '/api/pubseries', 'Virheelliset parametrit.'),
        ('PUT', '/api/tags', 'Virheellinen JSON'),
    ]
    # These views take the bytes as one more kind of broken JSON.
    for body in (BROKEN_JSON, '', NOT_UTF8)
]

# These add the parser's own words to the message.
NO_JSON_WITH_DETAIL = [
    Refused('POST', '/api/works/omnibus', 'Virheellinen JSON: ',
            who='admin', body=BROKEN_JSON),
    Refused('POST', '/api/works/omnibus', 'Virheellinen JSON: ',
            who='admin', body=''),
    # Without a body this one answers 200: it has defaults.
    Refused('POST', '/api/works/random/incomplete', 'Virheellinen JSON: ',
            body=BROKEN_JSON),
    Refused('POST', '/api/works/read', 'Virheellinen JSON: ',
            who='user', body=BROKEN_JSON),
    Refused('POST', '/api/works/read', 'Virheellinen JSON: ',
            who='user', body=''),
    Refused('PUT', '/api/works/read', 'Virheellinen JSON: ',
            who='user', body=BROKEN_JSON),
    Refused('PUT', '/api/works/read', 'Virheellinen JSON: ',
            who='user', body=''),
]


@pytest.mark.parametrize('case', NO_JSON, ids=lambda case: case.name)
def test_body_that_is_no_json_is_400(
    client: FlaskClient, logins: Logins, case: Refused
) -> None:
    assert _msg(_send(client, logins, case)) == case.msg


@pytest.mark.parametrize(
    'case', NO_JSON_WITH_DETAIL, ids=lambda case: case.name)
def test_body_that_is_no_json_is_400_with_the_parsers_words(
    client: FlaskClient, logins: Logins, case: Refused
) -> None:
    message = _msg(_send(client, logins, case))

    assert message.startswith(case.msg)
    assert len(message) > len(case.msg)


# ---------------------------------------------------------------------------
# Requests that end in an exception nothing catches
# ---------------------------------------------------------------------------
# A client gets a 500 for each of these. Flask in testing mode hands
# the exception to the test instead, so the exception is what can be
# pinned: its type, not its words, which Python changes. They are
# listed in the plan under "Found on the way" and not fixed here.

UNHANDLED = [
    Unhandled('GET', f'/api/works/read/{SUPERSCRIPT_TWO}', ValueError),
    Unhandled('DELETE', f'/api/works/{SUPERSCRIPT_TWO}/read/{NOWHERE}',
              ValueError, who='admin'),
    Unhandled('DELETE', f'/api/works/{NOWHERE}/read/{SUPERSCRIPT_TWO}',
              ValueError, who='admin'),
    # JSON, but not of the shape the view goes on to read.
    Unhandled('POST', f'/api/issues/{NOWHERE}/contributors', TypeError,
              who='admin', body='null'),
    Unhandled('PUT', f'/api/issues/{NOWHERE}/contributors', TypeError,
              who='admin', body='null'),
    Unhandled('POST', '/api/pubseries', TypeError, who='admin', body='[]'),
    Unhandled('POST', '/api/pubseries', KeyError, who='admin', body='{}'),
    Unhandled('PUT', '/api/pubseries', TypeError, who='admin', body='[]'),
    Unhandled('PUT', '/api/pubseries', KeyError, who='admin', body='{}'),
    Unhandled('PUT', '/api/tags', TypeError, who='admin', body='[]'),
    Unhandled('PUT', '/api/tags', KeyError, who='admin', body='{}'),
    Unhandled('POST', '/api/works/omnibus', TypeError, who='admin',
              body='null'),
    Unhandled('POST', '/api/works/read', AttributeError, who='user',
              body='[]'),
    Unhandled('PUT', '/api/works/read', AttributeError, who='user',
              body='[]'),
    # These views catch broken JSON only, not bytes that are no text.
    Unhandled('POST', '/api/works/omnibus', UnicodeDecodeError,
              who='admin', body=NOT_UTF8),
    Unhandled('POST', '/api/works/random/incomplete', UnicodeDecodeError,
              body=NOT_UTF8),
    Unhandled('POST', '/api/works/read', UnicodeDecodeError, who='user',
              body=NOT_UTF8),
    Unhandled('PUT', '/api/works/read', UnicodeDecodeError, who='user',
              body=NOT_UTF8),
]


@pytest.mark.parametrize('case', UNHANDLED, ids=lambda case: case.name)
def test_request_ends_in_an_exception_nothing_catches(
    client: FlaskClient, logins: Logins, case: Unhandled
) -> None:
    with pytest.raises(case.error) as caught:
        _send(client, logins, case)

    # Not a subclass: UnicodeDecodeError is a ValueError too.
    assert type(caught.value) is case.error


# ---------------------------------------------------------------------------
# The rest
# ---------------------------------------------------------------------------

def test_random_incomplete_with_a_list_for_a_body_is_500(
    client: FlaskClient,
) -> None:
    # The implementation catches every exception, so its own
    # AttributeError comes back as a database error.
    response = client.post(
        '/api/works/random/incomplete', data='[]',
        content_type='application/json')

    assert _msg(response, 500) == 'Database error occurred'



def test_new_pubseries_without_a_name_is_400(
    client: FlaskClient, logins: Logins
) -> None:
    response = client.post(
        '/api/pubseries', json={'data': {}}, headers=logins.admin)

    assert _msg(response) == 'PubseriesCreate: Nimi puuttuu.'


def test_issue_contributors_that_could_not_be_saved_are_500(
    client: FlaskClient,
    logins: Logins,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The view answers 500 when update_issue_contributors says it
    failed, which it does after a database error. Here a stand-in
    says so: a hand-made answer, nothing is saved."""
    asked: list[tuple[int, object]] = []

    def failing(_session: object, issue_id: int, params: object) -> bool:
        asked.append((issue_id, params))
        return False

    patch_in_route_modules(
        monkeypatch, 'issues', 'update_issue_contributors', failing)

    response = client.post(
        f'/api/issues/{NOWHERE}/contributors', json=[],
        headers=logins.admin)

    assert _msg(response, 500) == 'Kontribuuttorien päivitys epäonnistui.'
    assert asked == [(NOWHERE, [])]
