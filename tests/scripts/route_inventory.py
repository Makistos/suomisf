"""
Compare the routes the application serves with the frozen inventory
(tests/fixtures/contract/routes.json), or write the inventory again.

Usage:
    pdm run python tests/scripts/route_inventory.py           # compare
    pdm run python tests/scripts/route_inventory.py --write   # rewrite

Comparing ends with exit code 1 when the two differ. Rewrite the file
only when a route was added or removed, or its protection changed, on
purpose: the diff of routes.json then shows exactly that.
"""
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
# As in conftest: importing app loads a dotenv file and connects to its
# database. Always the test database's file, never the main one.
os.environ['SUOMISF_DOTENV'] = '.env.e2e'

from tests.support.routes import (  # noqa: E402
    INVENTORY,
    RouteInfo,
    auth_counts,
    dump_routes,
    frozen_routes,
    method_paths,
    served_routes,
)


def describe(routes: list[RouteInfo]) -> str:
    """Number of routes and of each auth kind, on one line."""
    kinds = ', '.join(
        f'{count} {kind}' for kind, count in auth_counts(routes).items()
    )
    return f'{len(routes)} routes: {kinds}'


def differences(
    served: list[RouteInfo], frozen: list[RouteInfo]
) -> list[str]:
    """What the application serves differently from the inventory."""
    now, then = method_paths(served), method_paths(frozen)
    lines = []
    for method, path in sorted(now.keys() - then.keys()):
        lines.append(f'not in the inventory: {method} {path}')
    for method, path in sorted(then.keys() - now.keys()):
        lines.append(f'no longer served: {method} {path}')
    for method, path in sorted(now.keys() & then.keys()):
        if now[method, path] != then[method, path]:
            lines.append(
                f'auth changed: {method} {path}: '
                f'{then[method, path]} -> {now[method, path]}'
            )
    return lines


def main() -> int:
    parser = argparse.ArgumentParser(
        description='Compare the served routes with routes.json.'
    )
    parser.add_argument(
        '--write', action='store_true',
        help='write routes.json from what the application serves',
    )
    args = parser.parse_args()

    served = served_routes()
    print(describe(served))
    if args.write:
        INVENTORY.parent.mkdir(parents=True, exist_ok=True)
        INVENTORY.write_text(dump_routes(served), encoding='utf-8')
        print(f'wrote {INVENTORY.relative_to(ROOT)}')
        return 0

    found = differences(served, frozen_routes())
    for line in found:
        print(line)
    if not found:
        print('same as the inventory')
    return 1 if found else 0


if __name__ == '__main__':
    sys.exit(main())
