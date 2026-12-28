"""
tests/support/routes.py itself: the route inventory is only as good as
its reading of paths and of who may call a handler.
"""
import ast
import json

import pytest

from tests.support.routes import (
    RouteInfo,
    auth_counts,
    auth_kind,
    dump_routes,
    fill_path,
    method_paths,
    neutral_path,
    parameters,
    routes_matching,
)


def _handler(source: str) -> ast.FunctionDef:
    """The first function of a source text."""
    node = ast.parse(source).body[0]
    assert isinstance(node, ast.FunctionDef)
    return node


def _route(path: str, *methods: str, auth: str = 'public') -> RouteInfo:
    return RouteInfo(
        methods=methods or ('GET',), path=path, auth=auth, module='api',
        view='view',
    )


@pytest.mark.parametrize('rule,expected', [
    ('/api/works', '/api/works'),
    ('/api/works/<int:workid>', '/api/works/{workid:int}'),
    ('/api/people/<person_id>', '/api/people/{person_id}'),
    ('/api/filter/<string:pattern>', '/api/filter/{pattern}'),
    ('/api/work/<int:a>/tags/<b>', '/api/work/{a:int}/tags/{b}'),
    ('/api/roles/', '/api/roles/'),
])
def test_neutral_path(rule: str, expected: str) -> None:
    assert neutral_path(rule) == expected


def test_neutral_path_refuses_an_unknown_converter() -> None:
    with pytest.raises(ValueError, match='path'):
        neutral_path('/static/<path:filename>')


def test_parameters_and_fill_path() -> None:
    path = '/api/work/{workid:int}/tags/{tagid}'

    assert parameters(path) == [('workid', 'int'), ('tagid', '')]
    assert parameters('/api/works') == []
    assert fill_path(path) == '/api/work/1/tags/1'
    assert fill_path(path, {'workid': 'abc'}) == '/api/work/abc/tags/1'
    assert fill_path(path, default='7') == '/api/work/7/tags/7'


def test_routes_matching_reads_int_and_text_parameters() -> None:
    tag = _route('/api/work/{workid}/tags/{tagid}', 'DELETE', 'PUT')
    tag_import = _route('/api/work/{work_id:int}/tags/import', 'POST')
    work = _route('/api/work/{workid:int}')
    routes = [tag, tag_import, work]

    assert routes_matching('/api/work/1/tags/import', routes) == [
        tag, tag_import]
    assert routes_matching('/api/work/abc/tags/import', routes) == [tag]
    assert routes_matching('/api/work/1', routes) == [work]
    # A parameter is one segment, and the whole path has to fit.
    assert routes_matching('/api/work/1/tags/2/3', routes) == []
    assert routes_matching('/api/work/abc', routes) == []
    assert routes_matching('/api/work/', routes) == []


@pytest.mark.parametrize('source,expected', [
    ('def view(): return 1', 'public'),
    ('@app.route("/x")\ndef view(): return 1', 'public'),
    ('@app.route("/x")\n@jwt_required()\ndef view(): pass', 'login'),
    ('@jwt_required(optional=True)\ndef view(): pass', 'optional'),
    ('@jwt_required(refresh=True)\ndef view(): pass', 'refresh'),
    ('@jwt_required(optional=False)\ndef view(): pass', 'login'),
    ('@jwt_admin_required()\ndef view(): pass', 'admin'),
    ('@jwt_self_or_admin_required("userid")\ndef view(): pass', 'self'),
    ('@jwt_admin_or_edition_owner_required()\ndef view(): pass', 'owner'),
    ('@jwt_admin_or_price_author_required()\ndef view(): pass', 'author'),
    ('@api_jwt.jwt_admin_required()\ndef view(): pass', 'admin'),
    ('def view():\n    return f(optional_user_id())', 'optional'),
    ('def view():\n    if put:\n        verify_jwt_in_request()', 'inline'),
    # The handler that verifies by itself decides, whatever else it
    # calls; a decorator decides before the body is looked at.
    (
        'def view():\n    verify_jwt_in_request()\n    optional_user_id()',
        'inline',
    ),
    ('@jwt_admin_required()\ndef view():\n    optional_user_id()', 'admin'),
])
def test_auth_kind(source: str, expected: str) -> None:
    assert auth_kind(_handler(source)) == expected


@pytest.mark.parametrize('source', [
    '@jwt_moderator_required()\ndef view(): pass',
    '@jwt_required(fresh=True)\ndef view(): pass',
    '@jwt_required(optional=FLAG)\ndef view(): pass',
    '@jwt_required()\n@jwt_admin_required()\ndef view(): pass',
])
def test_auth_kind_refuses_what_it_cannot_read(source: str) -> None:
    # Guessing public or login here would hide a change of protection.
    with pytest.raises(ValueError):
        auth_kind(_handler(source))


def test_method_paths_and_auth_counts() -> None:
    routes = [
        _route('/api/people', 'POST', 'PUT', auth='admin'),
        _route('/api/people'),
        _route('/api/login', 'POST', auth='optional'),
    ]

    assert method_paths(routes) == {
        ('POST', '/api/people'): 'admin',
        ('PUT', '/api/people'): 'admin',
        ('GET', '/api/people'): 'public',
        ('POST', '/api/login'): 'optional',
    }
    assert auth_counts(routes) == {'public': 1, 'optional': 1, 'admin': 1}


def test_dump_routes_is_sorted_json_with_short_lines() -> None:
    routes = [
        _route('/api/works/{workid:int}', 'DELETE', auth='admin'),
        _route('/api/people', 'POST', 'PUT', auth='admin'),
        _route('/api/people'),
    ]

    text = dump_routes(routes)

    assert json.loads(text) == [
        {'methods': ['GET'], 'path': '/api/people', 'auth': 'public',
         'module': 'api', 'view': 'view'},
        {'methods': ['POST', 'PUT'], 'path': '/api/people',
         'auth': 'admin', 'module': 'api', 'view': 'view'},
        {'methods': ['DELETE'], 'path': '/api/works/{workid:int}',
         'auth': 'admin', 'module': 'api', 'view': 'view'},
    ]
    assert text.endswith(']\n')
    assert max(len(line) for line in text.splitlines()) <= 79
    # One field per line: a changed route shows as changed lines.
    assert '    "methods": ["POST", "PUT"],\n' in text
