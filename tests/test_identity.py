"""
app/identity.py: who is making the request, for the code below the API
layer (docs/superpowers/plans/2026-12-28-fastapi-migration.md, Task 6).

Inside a request the answer is pinned from the outside, by the change
log tests: a change made through the API is logged under the id of
the user who made it (tests/api/test_change_log.py). That holds
whichever web framework answers; Task 9 adds the test that builds a
request in each of them.
"""
from __future__ import annotations

from app.identity import current_user_id


def test_nobody_outside_a_request() -> None:
    # A script that saves through the impl layer has no request, and
    # must get no exception for it.
    assert current_user_id() is None
