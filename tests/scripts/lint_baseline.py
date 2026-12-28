"""
Compare ruff's findings with the recorded baseline
(tests/fixtures/contract/ruff_baseline.json), or write the baseline
again.

Usage:
    pdm run python tests/scripts/lint_baseline.py           # compare
    pdm run python tests/scripts/lint_baseline.py --write   # rewrite

Comparing ends with exit code 1 when a file has more findings of a rule
than recorded. --write refuses in that case: the baseline only shrinks,
so fix the new findings instead. Rewrite it after findings were fixed
or files deleted.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tests.support.lint import (  # noqa: E402
    BASELINE,
    Counts,
    dump_counts,
    fixed_findings,
    load_baseline,
    new_findings,
    ruff_counts,
    total,
)


def report(title: str, lines: list[str]) -> None:
    """Print the lines under a title, or nothing when there are none."""
    if lines:
        print(f'{title} (file: rule before -> now):')
        for line in lines:
            print(f'  {line}')


def main() -> int:
    parser = argparse.ArgumentParser(
        description='Compare ruff findings with ruff_baseline.json.'
    )
    parser.add_argument(
        '--write', action='store_true',
        help='write ruff_baseline.json from the present findings',
    )
    args = parser.parse_args()

    now = ruff_counts()
    # Without a baseline everything is recorded as it is found.
    baseline: Counts = load_baseline() if BASELINE.exists() else now
    print(f'{total(now)} findings in {len(now)} files '
          f'(baseline: {total(baseline)} in {len(baseline)})')
    risen = new_findings(baseline, now)
    report('new findings', risen)
    if risen:
        if args.write:
            print('not written: the baseline does not grow')
        return 1
    if args.write:
        BASELINE.parent.mkdir(parents=True, exist_ok=True)
        BASELINE.write_text(dump_counts(now), encoding='utf-8')
        print(f'wrote {BASELINE.relative_to(ROOT)}')
        return 0
    report('fixed since the baseline, it can shrink',
           fixed_findings(baseline, now))
    return 0


if __name__ == '__main__':
    sys.exit(main())
