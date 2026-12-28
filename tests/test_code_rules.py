"""
Rules for the code the FastAPI migration adds
(docs/superpowers/plans/2026-12-28-fastapi-migration.md, "Global
Constraints"). Checked by parsing; the older code is not held to them.
"""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Files and folders the migration has added, from the repo root. A
# task that adds code lists it here. Test files are left out.
NEW_CODE = (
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
