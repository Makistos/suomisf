"""Tests for app/impl_helpers.py: apply_fields. No database rows are used."""
import pytest

from app.impl_helpers import apply_fields
from app.orm_decl import Issue

FIELDS = {'number': 'Numero', 'title': 'Otsikko', 'pages': 'Sivuja'}


def test_new_object_gets_the_fields_as_given():
    issue = Issue()
    apply_fields(issue, {'number': 3, 'title': '', 'year': 2099}, FIELDS)
    assert (issue.number, issue.title, issue.pages) == (3, '', None)
    # not in the table of fields
    assert issue.year is None


def test_changed_fields_are_set_and_their_old_values_kept():
    issue = Issue(number=3, title='Teema', pages=40)
    old_values = {'Tekijät': 'x'}
    apply_fields(issue, {'number': 4, 'title': 'Teema', 'pages': None},
                 FIELDS, old_values)
    assert (issue.number, issue.title, issue.pages) == (4, 'Teema', None)
    assert old_values == {'Tekijät': 'x', 'Numero': 3, 'Sivuja': 40}


@pytest.mark.parametrize('stored, given', [(None, ''), ('', None)])
def test_an_empty_text_is_no_change(stored, given):
    issue = Issue(title=stored)
    old_values = {}
    apply_fields(issue, {'title': given}, FIELDS, old_values)
    assert issue.title == stored
    assert old_values == {}


def test_zero_is_not_an_empty_number():
    issue = Issue(pages=None)
    old_values = {}
    apply_fields(issue, {'pages': 0}, FIELDS, old_values)
    assert issue.pages == 0
    assert old_values == {'Sivuja': None}
