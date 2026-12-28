"""
The routes the API serves, against the frozen inventory
(tests/fixtures/contract/routes.json, read by tests/support/routes.py).

The FastAPI migration moves every route to another framework. These
tests fail when a route disappears or appears, when who may call it
changes, or when text is accepted where a path wants a number.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.support.routes import (
    fill_path,
    frozen_routes,
    method_paths,
    parameters,
    routes_matching,
    served_routes,
)

if TYPE_CHECKING:
    from flask.testing import FlaskClient

TEST_USER = ('Test User', 'testpassword123')
ADMIN_ONLY = 'Toiminto vaatii ylläpitäjän oikeudet'

# With text in place of the number these two paths fit the pattern of
# another route, which answers instead of a plain 404: api_people's
# own awards route takes any text and calls abc an invalid id, and
# the route of one tag of a work has no POST.
ANSWERED_BY_ANOTHER_ROUTE = {
    ('GET', '/api/people/abc/awarded'): 400,
    ('POST', '/api/work/abc/tags/import'): 405,
}

FROZEN = frozen_routes()

# (id, method, path), parameters filled with 1.
Case = tuple[str, str, str]


def _admin_requests() -> list[Case]:
    """Every method of every admin route."""
    return [
        (f'{method} {route.path}', method, fill_path(route.path))
        for route in FROZEN if route.auth == 'admin'
        for method in route.methods
    ]


def _requests_with_text() -> list[Case]:
    """Each int parameter in turn replaced by abc."""
    return [
        (
            f'{route.methods[0]} {route.path} {name}',
            route.methods[0],
            fill_path(route.path, {name: 'abc'}),
        )
        for route in FROZEN
        for name, kind in parameters(route.path) if kind == 'int'
    ]


ADMIN_REQUESTS = _admin_requests()
MATCHING_NOTHING = [
    case for case in _requests_with_text()
    if not routes_matching(case[2], FROZEN)
]
MATCHING_ANOTHER_ROUTE = [
    case for case in _requests_with_text()
    if routes_matching(case[2], FROZEN)
]


@pytest.fixture(scope='module')
def user_headers(client: FlaskClient) -> dict[str, str]:
    """Test User's token. One login for the whole module: the token
    lasts 15 minutes, the module a few seconds."""
    response = client.post(
        '/api/login',
        json={'username': TEST_USER[0], 'password': TEST_USER[1]},
    )
    assert response.status_code == 200, response.get_data(as_text=True)
    return {'Authorization': f'Bearer {response.get_json()["access_token"]}'}


def test_served_routes_match_inventory() -> None:
    served = set(method_paths(served_routes()))
    frozen = set(method_paths(FROZEN))

    differences = [
        f'in routes.json but not served: {method} {path}'
        for method, path in sorted(frozen - served)
    ] + [
        f'served but not in routes.json: {method} {path}'
        for method, path in sorted(served - frozen)
    ]

    assert not differences, (
        '\n'.join(differences)
        + '\n(a route added or removed on purpose is recorded with '
        'tests/scripts/route_inventory.py --write)'
    )


def test_auth_kinds_match_inventory() -> None:
    served = method_paths(served_routes())
    frozen = method_paths(FROZEN)

    changed = [
        f'{method} {path}: {frozen[method, path]} -> {served[method, path]}'
        for method, path in sorted(served.keys() & frozen.keys())
        if served[method, path] != frozen[method, path]
    ]

    assert not changed, (
        'routes whose protection differs from routes.json:\n'
        + '\n'.join(changed)
    )


@pytest.mark.parametrize(
    'method,path',
    [case[1:] for case in ADMIN_REQUESTS],
    ids=[case[0] for case in ADMIN_REQUESTS],
)
def test_admin_route_with_user_token_is_403(
    client: FlaskClient, user_headers: dict[str, str], method: str,
    path: str,
) -> None:
    response = getattr(client, method.lower())(path, headers=user_headers)

    assert response.status_code == 403
    # JSON text, though it is sent as text/html.
    assert response.get_json(force=True) == {'msg': ADMIN_ONLY}


@pytest.mark.parametrize(
    'method,path',
    [case[1:] for case in MATCHING_NOTHING],
    ids=[case[0] for case in MATCHING_NOTHING],
)
def test_int_parameter_rejects_text(
    client: FlaskClient, method: str, path: str
) -> None:
    response = getattr(client, method.lower())(path)

    assert response.status_code == 404


def test_text_in_int_parameter_can_fit_another_route(
    client: FlaskClient,
) -> None:
    fitting = {(method, path) for _, method, path in MATCHING_ANOTHER_ROUTE}
    assert fitting == set(ANSWERED_BY_ANOTHER_ROUTE)

    for (method, path), status in ANSWERED_BY_ANOTHER_ROUTE.items():
        response = getattr(client, method.lower())(path)
        assert response.status_code == status, f'{method} {path}'
