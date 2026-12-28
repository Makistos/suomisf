"""
Lint: no file has more ruff findings of a rule than the baseline
(tests/fixtures/contract/ruff_baseline.json) records. See
tests/support/lint.py for why it counts instead of demanding a clean
tree.
"""
from pathlib import Path

from tests.support.lint import (
    fixed_findings,
    load_baseline,
    new_findings,
    ruff_counts,
    total,
)


def test_no_new_ruff_findings() -> None:
    found = new_findings(load_baseline(), ruff_counts())
    assert not found, (
        'new ruff findings (file: rule before -> now). Fix them; the '
        'baseline is not written again to let them in:\n'
        + '\n'.join(found)
    )


def test_ruff_counts_reads_findings_per_file_and_rule(
    tmp_path: Path,
) -> None:
    # Its own settings, so that neither the repo's nor the user's apply.
    (tmp_path / 'ruff.toml').write_text(
        '[lint]\nselect = ["F"]\n', encoding='utf-8')
    (tmp_path / 'pkg').mkdir()
    (tmp_path / 'pkg' / 'unused.py').write_text(
        'import os\nimport sys\n', encoding='utf-8')
    (tmp_path / 'clean.py').write_text('VALUE = 1\n', encoding='utf-8')

    counts = ruff_counts(tmp_path)

    assert counts == {'pkg/unused.py': {'F401': 2}}
    assert total(counts) == 2


def test_a_higher_count_is_reported() -> None:
    baseline = {'app/a.py': {'E501': 2, 'E741': 1}}
    now = {'app/a.py': {'E501': 3, 'E741': 1}}

    assert new_findings(baseline, now) == ['app/a.py: E501 2 -> 3']


def test_a_lower_count_passes() -> None:
    baseline = {'app/a.py': {'E501': 2}, 'app/b.py': {'C408': 1}}
    now = {'app/a.py': {'E501': 1}}

    assert new_findings(baseline, now) == []
    assert fixed_findings(baseline, now) == [
        'app/a.py: E501 2 -> 1',
        'app/b.py: C408 1 -> 0',
    ]


def test_a_finding_in_an_unknown_file_is_reported() -> None:
    baseline = {'app/a.py': {'E501': 2}}
    now = {'app/a.py': {'E501': 2}, 'app/new.py': {'E501': 1}}

    assert new_findings(baseline, now) == ['app/new.py: E501 0 -> 1']


def test_a_rule_new_to_a_known_file_is_reported() -> None:
    baseline = {'app/a.py': {'E501': 2}}
    now = {'app/a.py': {'E501': 2, 'B905': 1}}

    assert new_findings(baseline, now) == ['app/a.py: B905 0 -> 1']
