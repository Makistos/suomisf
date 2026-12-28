"""
Lint as "no new findings".

ruff reports several hundred findings in code that is older than its
rules. tests/fixtures/contract/ruff_baseline.json records how many
findings of each rule every file has; test_no_new_ruff_findings fails
when a count rises, or when a file the baseline does not know has any.
Counts, not line numbers: moving code inside a file does not trip it.

The baseline only shrinks. Write it again
(`pdm run python tests/scripts/lint_baseline.py --write`) after
findings were fixed or files deleted, never to let a new finding in.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASELINE = ROOT / 'tests' / 'fixtures' / 'contract' / 'ruff_baseline.json'

# {file: {rule: number of findings}}, files relative to the repo root.
Counts = dict[str, dict[str, int]]


def ruff_counts(root: Path = ROOT) -> Counts:
    """Number of findings `ruff check` reports under root, per file
    and rule."""
    result = subprocess.run(
        [sys.executable, '-m', 'ruff', 'check', '--output-format', 'json',
         '.'],
        cwd=root, capture_output=True, text=True, check=False,
    )
    # 0 is a clean tree and 1 a tree with findings; anything else means
    # ruff itself failed, which must not pass for a clean tree.
    if result.returncode not in (0, 1):
        raise RuntimeError(f'ruff check failed: {result.stderr.strip()}')
    counts: Counts = {}
    for finding in json.loads(result.stdout):
        file = Path(os.path.relpath(finding['filename'], root)).as_posix()
        # A file ruff cannot parse has a finding without a rule code.
        rule = finding['code'] or 'syntax-error'
        rules = counts.setdefault(file, {})
        rules[rule] = rules.get(rule, 0) + 1
    return counts


def total(counts: Counts) -> int:
    """Number of findings in all files together."""
    return sum(sum(rules.values()) for rules in counts.values())


def new_findings(baseline: Counts, now: Counts) -> list[str]:
    """Every file and rule with more findings than the baseline
    records. A file or a rule the baseline does not know starts from
    zero."""
    lines = []
    for file in sorted(now):
        known = baseline.get(file, {})
        for rule in sorted(now[file]):
            before, after = known.get(rule, 0), now[file][rule]
            if after > before:
                lines.append(f'{file}: {rule} {before} -> {after}')
    return lines


def fixed_findings(baseline: Counts, now: Counts) -> list[str]:
    """Every file and rule with fewer findings than the baseline
    records: there the baseline can shrink."""
    lines = []
    for file in sorted(baseline):
        current = now.get(file, {})
        for rule in sorted(baseline[file]):
            before, after = baseline[file][rule], current.get(rule, 0)
            if after < before:
                lines.append(f'{file}: {rule} {before} -> {after}')
    return lines


def load_baseline() -> Counts:
    """The recorded counts."""
    return json.loads(BASELINE.read_text(encoding='utf-8'))


def dump_counts(counts: Counts) -> str:
    """Counts as JSON text, files and rules in alphabetical order."""
    return json.dumps(counts, indent=2, sort_keys=True) + '\n'
