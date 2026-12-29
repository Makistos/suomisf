"""
Rules for the code the FastAPI migration adds
(docs/superpowers/plans/2026-12-28-fastapi-migration.md, "Global
Constraints"). Checked by parsing; the older code is not held to them.
"""
import ast
from pathlib import Path

from tests.support.routes import frozen_routes

ROOT = Path(__file__).resolve().parents[1]

# Files and folders the migration has added, from the repo root. A
# task that adds code lists it here. Test files are left out.
NEW_CODE = (
    'app/identity.py',
    'tests/support',
    'tests/scripts/route_inventory.py',
    'tests/scripts/lint_baseline.py',
)


def new_code_files() -> list[Path]:
    """Every Python file under the places of NEW_CODE."""
    files: list[Path] = []
    for place in NEW_CODE:
        path = ROOT / place
        files.extend(sorted(path.rglob('*.py')) if path.is_dir() else [path])
    return files


def missing_annotations(source: str) -> list[str]:
    """Where a function of the source lacks a type hint, as
    'line function: what'. Methods need none on self or cls."""
    missing = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        spec = node.args
        positional = spec.posonlyargs + spec.args
        if positional and positional[0].arg in ('self', 'cls'):
            positional = positional[1:]
        parameters = positional + spec.kwonlyargs
        parameters += [arg for arg in (spec.vararg, spec.kwarg) if arg]
        for parameter in parameters:
            if parameter.annotation is None:
                missing.append(
                    f'{node.lineno} {node.name}: parameter {parameter.arg}'
                )
        if node.returns is None:
            missing.append(f'{node.lineno} {node.name}: return value')
    return missing


def test_new_code_is_annotated() -> None:
    missing = [
        f'{file.relative_to(ROOT)}:{line}'
        for file in new_code_files()
        for line in missing_annotations(file.read_text(encoding='utf-8'))
    ]
    assert not missing, (
        'functions without type hints (file:line function: what):\n'
        + '\n'.join(missing)
    )


def test_listed_new_code_exists() -> None:
    # A place that is gone or misspelt would be checked by nobody.
    absent = [place for place in NEW_CODE if not (ROOT / place).exists()]
    assert not absent
    assert new_code_files()


def test_missing_annotations_are_found() -> None:
    source = (
        'def plain(a, b: int = 1, *rest, key, **more):\n'
        '    def inner(x: int):\n'
        '        return x\n'
        '    return inner\n'
        'class Thing:\n'
        '    async def method(self, value) -> None:\n'
        '        pass\n'
    )

    assert missing_annotations(source) == [
        '1 plain: parameter a',
        '1 plain: parameter key',
        '1 plain: parameter rest',
        '1 plain: parameter more',
        '1 plain: return value',
        '2 inner: return value',
        '6 method: parameter value',
    ]


def test_annotated_code_has_nothing_missing() -> None:
    source = (
        'def plain(a: int, *rest: str, key: bool, **more: int) -> int:\n'
        '    return a\n'
        'class Thing:\n'
        '    def method(self, value: int) -> None:\n'
        '        pass\n'
        '    @classmethod\n'
        '    def make(cls) -> "Thing":\n'
        '        return cls()\n'
        'double = lambda x: 2 * x\n'
    )

    assert missing_annotations(source) == []


# Importing the route modules is how their routes get registered, and
# only this file does it. What other code wants from a route module is
# moved to the impl layer first: the Flask route modules are deleted
# at the end of the migration (Task 38).
REGISTRAR = 'app/__init__.py'
IMPORTING_FOLDERS = ('app', 'scripts', 'tests')


def route_modules() -> set[str]:
    """The modules of `app` that hold the routes, by name ('api',
    'api_works', ...), from the frozen inventory."""
    return {route.module for route in frozen_routes()}


def _imported_from(node: ast.ImportFrom, package: str) -> str:
    """The module a `from ... import` names, a relative one resolved
    against the package the file is in."""
    if not node.level:
        return node.module or ''
    parents = package.split('.') if package else []
    parents = parents[:len(parents) - (node.level - 1)]
    return '.'.join(parents + ([node.module] if node.module else []))


def route_module_imports(
    source: str, package: str, modules: set[str]
) -> list[str]:
    """Where the source imports one of the route modules, as
    'line module'. `package` is the package the source file is in
    ('app', 'tests.api'; '' at the top), for its relative imports."""
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            origin = _imported_from(node, package)
            # `from app import api_works` names the module too.
            names = [origin]
            names += [f'{origin}.{alias.name}' for alias in node.names]
        else:
            continue
        for name in names:
            parts = name.split('.')
            if len(parts) > 1 and parts[0] == 'app' and parts[1] in modules:
                hit = f'{node.lineno} {parts[1]}'
                if hit not in found:
                    found.append(hit)
    return sorted(found, key=lambda hit: int(hit.split()[0]))


def test_only_the_app_imports_route_modules() -> None:
    modules = route_modules()
    offenders = []
    for folder in IMPORTING_FOLDERS:
        for file in sorted((ROOT / folder).rglob('*.py')):
            relative = file.relative_to(ROOT)
            if relative.as_posix() == REGISTRAR:
                continue
            offenders += [
                f'{relative}:{hit}'
                for hit in route_module_imports(
                    file.read_text(encoding='utf-8'),
                    '.'.join(relative.parent.parts), modules)
            ]
    assert not offenders, (
        'route modules imported outside app/__init__.py '
        '(file:line module):\n' + '\n'.join(offenders)
    )


def test_the_app_imports_every_route_module() -> None:
    # The rule above would be empty talk if the inventory's modules
    # were not the ones the application loads.
    source = (ROOT / REGISTRAR).read_text(encoding='utf-8')
    modules = route_modules()

    imported = {
        hit.split()[1]
        for hit in route_module_imports(source, 'app', modules)
    }

    assert len(modules) == 26
    assert imported == modules


SOME_ROUTE_MODULES = {'api', 'api_works', 'api_tags', 'api_people'}


def test_route_module_imports_are_found() -> None:
    source = (
        'import os, app.api_works as works\n'
        'from app.api import search_with_fts\n'
        'from app import app, api_tags\n'
        'from . import api_people\n'
        'from .api_tags import tag_list\n'
        'def later() -> None:\n'
        '    from app.api_works import x, y\n'
    )

    assert route_module_imports(source, 'app', SOME_ROUTE_MODULES) == [
        '1 api_works',
        '2 api',
        '3 api_tags',
        '4 api_people',
        '5 api_tags',
        '7 api_works',
    ]


def test_relative_imports_are_resolved_from_the_files_package() -> None:
    source = (
        'from .. import api_works\n'
        'from ..api_tags import tag_list\n'
        'from . import api_people\n'
    )

    # `..` is app for a file of app.web, app.web for one of its routers.
    assert route_module_imports(
        source, 'app.web', SOME_ROUTE_MODULES) == [
        '1 api_works', '2 api_tags']
    assert route_module_imports(
        source, 'app.web.routers', SOME_ROUTE_MODULES) == []


def test_other_imports_are_no_route_module_imports() -> None:
    source = (
        'import app\n'
        'import api_works\n'
        'from app import app, db_url\n'
        'from app.api_helpers import make_api_response\n'
        'from app.api_jwt import jwt_admin_required\n'
        'from app.impl_works import api_works\n'
        'from tests.api import api_tags\n'
        'from . import impl_tags\n'
        'from .impl import api\n'
    )

    assert route_module_imports(source, 'app', SOME_ROUTE_MODULES) == []
