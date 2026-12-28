"""
The routes the API serves, in a form that fits Flask and FastAPI alike.

served_routes() asks the application. frozen_routes() reads
tests/fixtures/contract/routes.json: the list the FastAPI migration has
to leave as it is. Regenerate the file with
`pdm run python tests/scripts/route_inventory.py --write` when a route
is added or removed, or its protection changes, on purpose.
"""
from __future__ import annotations

import ast
import inspect
import json
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INVENTORY = ROOT / 'tests' / 'fixtures' / 'contract' / 'routes.json'

# What a caller needs: nothing; a token only if it has one; a valid
# token; the refresh token; an admin; the user in the path or an admin;
# the edition's owner or an admin; whoever added the price or an admin;
# or what the handler itself decides, possibly per method.
AUTH_KINDS = (
    'public', 'optional', 'login', 'refresh', 'admin', 'self', 'owner',
    'author', 'inline',
)

_DECORATOR_KINDS = {
    'jwt_admin_required': 'admin',
    'jwt_self_or_admin_required': 'self',
    'jwt_admin_or_edition_owner_required': 'owner',
    'jwt_admin_or_price_author_required': 'author',
}
# Calls in a handler's body that mean it reads the token itself. The
# first one found decides.
_BODY_KINDS = {
    'verify_jwt_in_request': 'inline',
    'optional_user_id': 'optional',
}
# Flask adds these to a rule by itself; FastAPI does not.
_IMPLIED_METHODS = {'HEAD', 'OPTIONS'}

_FLASK_PARAMETER = re.compile(
    r'<(?:(?P<converter>[^:<>]+):)?(?P<name>[^:<>]+)>'
)
_PARAMETER = re.compile(r'\{(?P<name>\w+)(?::(?P<kind>\w+))?\}')


@dataclass(frozen=True)
class RouteInfo:
    """One rule: a path pattern and the methods it declares."""
    methods: tuple[str, ...]
    path: str
    auth: str
    module: str
    view: str


def _sort_key(route: RouteInfo) -> tuple[str, tuple[str, ...]]:
    return route.path, route.methods


def neutral_path(rule: str) -> str:
    """A Flask rule in the neutral form: <int:x> -> {x:int}, <x> -> {x}."""
    def swap(match: re.Match[str]) -> str:
        converter, name = match['converter'], match['name']
        if converter in (None, 'string'):
            return '{' + name + '}'
        if converter == 'int':
            return '{' + name + ':int}'
        raise ValueError(f'{rule}: no neutral form for <{converter}:>')

    return _FLASK_PARAMETER.sub(swap, rule)


def parameters(path: str) -> list[tuple[str, str]]:
    """(name, kind) of each parameter of a neutral path; kind '' or 'int'."""
    return [
        (match['name'], match['kind'] or '')
        for match in _PARAMETER.finditer(path)
    ]


def fill_path(
    path: str, values: dict[str, str] | None = None, default: str = '1'
) -> str:
    """The path with `values` in place of the parameters named there
    and `default` in place of the others."""
    chosen = values or {}
    return _PARAMETER.sub(
        lambda match: chosen.get(match['name'], default), path
    )


@lru_cache(maxsize=None)
def _pattern(path: str) -> re.Pattern[str]:
    """What a neutral path matches, as both frameworks read it: a
    parameter is one segment, an int parameter digits only."""
    parts = []
    position = 0
    for match in _PARAMETER.finditer(path):
        parts.append(re.escape(path[position:match.start()]))
        parts.append(r'\d+' if match['kind'] == 'int' else '[^/]+')
        position = match.end()
    parts.append(re.escape(path[position:]))
    return re.compile(''.join(parts))


def routes_matching(
    path: str, routes: Iterable[RouteInfo]
) -> list[RouteInfo]:
    """The routes whose pattern a request path matches, whatever the
    method."""
    return [
        route for route in routes if _pattern(route.path).fullmatch(path)
    ]


def method_paths(routes: Iterable[RouteInfo]) -> dict[tuple[str, str], str]:
    """Auth kind of every (method, path) pair the routes answer."""
    return {
        (method, route.path): route.auth
        for route in routes
        for method in route.methods
    }


def auth_counts(routes: Iterable[RouteInfo]) -> dict[str, int]:
    """Number of routes of each auth kind, in the order of AUTH_KINDS."""
    counted = Counter(route.auth for route in routes)
    return {kind: counted[kind] for kind in AUTH_KINDS if counted[kind]}


def _name(node: ast.expr) -> str:
    """What a call or a decorator refers to: f, m.f and f(...) give f."""
    if isinstance(node, ast.Call):
        return _name(node.func)
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Name):
        return node.id
    return ''


def _jwt_required_kind(decorator: ast.expr) -> str:
    """login, optional or refresh, from jwt_required's arguments."""
    flags: dict[str, bool] = {}
    keywords = decorator.keywords if isinstance(decorator, ast.Call) else []
    for keyword in keywords:
        value = keyword.value
        known = keyword.arg in ('optional', 'refresh')
        if not known or not isinstance(value, ast.Constant):
            # fresh=, locations= and computed values would be kinds of
            # their own: name them here before using them.
            raise ValueError(
                f'jwt_required({ast.unparse(keyword)}): unknown auth kind'
            )
        flags[str(keyword.arg)] = value.value is True
    if flags.get('refresh'):
        return 'refresh'
    if flags.get('optional'):
        return 'optional'
    return 'login'


def _decorator_kind(decorator: ast.expr) -> str | None:
    """Auth kind a decorator sets; None when it is not about auth."""
    name = _name(decorator)
    if name in _DECORATOR_KINDS:
        return _DECORATOR_KINDS[name]
    if name == 'jwt_required':
        return _jwt_required_kind(decorator)
    if 'jwt' in name:
        raise ValueError(f'@{name}: unknown auth decorator')
    return None


def auth_kind(function: ast.FunctionDef) -> str:
    """Auth kind of a handler, from its decorators and its body."""
    kinds = [
        kind for kind in map(_decorator_kind, function.decorator_list)
        if kind is not None
    ]
    if len(kinds) > 1:
        raise ValueError(f'{function.name}: {len(kinds)} auth decorators')
    if kinds:
        return kinds[0]
    called = {
        _name(node)
        for statement in function.body
        for node in ast.walk(statement)
        if isinstance(node, ast.Call)
    }
    for name, kind in _BODY_KINDS.items():
        if name in called:
            return kind
    return 'public'


def _functions(source: Path) -> dict[str, ast.FunctionDef]:
    """The module-level functions of a source file, by name."""
    tree = ast.parse(source.read_text(encoding='utf-8'))
    return {
        node.name: node for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }


def _flask_routes() -> list[RouteInfo]:
    """The Flask app's rules, without the static route."""
    # Imported here: the app connects to the database when imported,
    # and reading the frozen list needs neither.
    from app import app

    functions: dict[Path, dict[str, ast.FunctionDef]] = {}
    routes = []
    for rule in app.url_map.iter_rules():
        if rule.endpoint == 'static':
            continue
        view = inspect.unwrap(app.view_functions[rule.endpoint])
        source = Path(view.__code__.co_filename)
        if source not in functions:
            functions[source] = _functions(source)
        routes.append(RouteInfo(
            methods=tuple(sorted((rule.methods or set()) - _IMPLIED_METHODS)),
            path=neutral_path(rule.rule),
            auth=auth_kind(functions[source][view.__name__]),
            module=source.stem,
            view=view.__name__,
        ))
    return routes


def served_routes() -> list[RouteInfo]:
    """Every route the application answers, sorted by path."""
    return sorted(_flask_routes(), key=_sort_key)


def dump_routes(routes: Iterable[RouteInfo]) -> str:
    """The routes as JSON text, one short line per field: a changed
    route shows as a changed line."""
    blocks = []
    for route in sorted(routes, key=_sort_key):
        fields = {
            'methods': list(route.methods),
            'path': route.path,
            'auth': route.auth,
            'module': route.module,
            'view': route.view,
        }
        lines = [
            f'    {json.dumps(key)}: {json.dumps(value, ensure_ascii=False)}'
            for key, value in fields.items()
        ]
        blocks.append('  {\n' + ',\n'.join(lines) + '\n  }')
    return '[\n' + ',\n'.join(blocks) + '\n]\n'


def frozen_routes() -> list[RouteInfo]:
    """The routes of routes.json, sorted by path."""
    entries = json.loads(INVENTORY.read_text(encoding='utf-8'))
    return sorted(
        (
            RouteInfo(
                methods=tuple(entry['methods']),
                path=entry['path'],
                auth=entry['auth'],
                module=entry['module'],
                view=entry['view'],
            )
            for entry in entries
        ),
        key=_sort_key,
    )
