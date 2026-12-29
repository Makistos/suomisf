"""
The `db_session` fixture of tests/conftest.py: a plain SQLAlchemy
session on the test database, new for each test, and what it did not
commit is gone when the test is over
(docs/superpowers/plans/2026-12-28-fastapi-migration.md, Task 5).
"""
from __future__ import annotations

from collections.abc import Iterator

import pytest
from sqlalchemy.orm import Session

from app.orm_decl import Country
from app.route_helpers import new_session

MARK = 'db_session test, not committed'


def _marked(session: Session) -> int:
    return session.query(Country).filter(Country.name == MARK).count()


@pytest.fixture
def nothing_left_behind() -> Iterator[None]:
    """Asked for before `db_session`, so that it is finished after
    it: this looks at the database once that session has closed."""
    yield
    with new_session() as session:
        assert _marked(session) == 0


def test_it_is_a_plain_session_on_the_test_database(
    db_session: Session,
) -> None:
    # Flask-SQLAlchemy's session is a scoped_session, which is no
    # Session and needs an application context.
    assert isinstance(db_session, Session)
    assert db_session.get_bind().url.database == 'suomisf_test'


def test_what_it_did_not_commit_is_gone_afterwards(
    nothing_left_behind: None, db_session: Session
) -> None:
    # An existing row is renamed: a new one would use up an id.
    country = db_session.query(Country).order_by(Country.id).first()
    assert country is not None
    country.name = MARK
    db_session.flush()

    assert _marked(db_session) == 1
    with new_session() as other:
        assert _marked(other) == 0
