"""
Award import end to end: scrape (a captured page), match, save.

The award comes from its own migration, so that is tested here too. No
network: the page is a fixture.
"""

import os
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import text

from app.route_helpers import new_session
from .test_works import TEST_ADMIN_NAME, TEST_ADMIN_PASSWORD

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
MIGRATION = os.path.join(ROOT, "migrations", "067_add_kalevi_jantti.sql")
PAGE = os.path.join(ROOT, "tests", "fixtures", "awards",
                    "kalevi_jantti_excerpt.html")
NAME = "Kalevi Jäntin palkinto"
CATEGORY = "Paras kaunokirjallinen teos"


def _run(sql, **params):
    session = new_session()
    result = session.execute(text(sql), params)
    rows = result.all() if result.returns_rows else []
    session.commit()
    return rows


@pytest.fixture
def award_id(app):
    """The award as the migration adds it; run twice, as it may be."""
    with open(MIGRATION, encoding="utf-8") as fh:
        sql = fh.read()
    with app.app_context():
        for _ in range(2):
            _run(sql)
        [(aid,)] = _run("SELECT id FROM suomisf.award WHERE name = :n",
                        n=NAME)
        yield aid
        for table in ("awarded", "awardlink", "awardcategories"):
            _run(f"DELETE FROM suomisf.{table} WHERE award_id = :a", a=aid)
        _run("DELETE FROM suomisf.award WHERE id = :a", a=aid)
        _run("DELETE FROM suomisf.awardcategory WHERE name = :n",
             n=CATEGORY)


@pytest.fixture
def preview(api_client, award_id):
    api_client.login(TEST_ADMIN_NAME, TEST_ADMIN_PASSWORD)

    def get():
        with open(PAGE, "rb") as fh, \
                patch("app.impl_award_import._get",
                      return_value=MagicMock(content=fh.read())):
            response = api_client.get(
                f"/api/awards/{award_id}/import/preview")
        assert response.status_code == 200
        return response.data
    return get


def test_migration_adds_the_award_with_its_category(api_client, award_id):
    award = api_client.get(f"/api/awards/{award_id}").data
    assert award["name"] == NAME
    assert award["domestic"] is True
    assert award["has_import_source"] is True
    assert [c["name"] for c in award["categories"]] == [CATEGORY]
    assert [link["link"] for link in award["links"]] == [
        "https://fi.wikipedia.org/wiki/Kalevi_J%C3%A4ntin_palkinto"]


def test_a_collection_and_a_novel_win_in_the_same_category(preview):
    data = preview()
    assert data["errors"] == []
    matched = {e["title"]: (e["year"], e["our_category"], e["status"])
               for e in data["entries"] if e["target_id"]}
    assert matched == {
        "Älä maksa lautturille": (1993, CATEGORY, "new"),
        "Teemestarin kirja": (2012, CATEGORY, "new"),
    }


def test_saved_winners_keep_their_category_and_are_not_offered_again(
        api_client, award_id, preview):
    chosen = [{k: e[k] for k in ("match_type", "target_id", "category_id",
                                 "year")}
              for e in preview()["entries"] if e["status"] == "new"]
    response = api_client.post(f"/api/awards/{award_id}/import",
                               data={"data": {"winners": chosen}})
    assert response.status_code == 200
    rows = _run("""
        SELECT w.title, aw.year, c.name FROM suomisf.awarded aw
        JOIN suomisf.work w ON w.id = aw.work_id
        JOIN suomisf.awardcategory c ON c.id = aw.category_id
        WHERE aw.award_id = :a ORDER BY aw.year""", a=award_id)
    assert [tuple(r) for r in rows] == [
        ("Älä maksa lautturille", 1993, CATEGORY),
        ("Teemestarin kirja", 2012, CATEGORY),
    ]
    assert preview()["counts"] == {
        "new": 0, "awarded": 2, "not_found": 18, "ambiguous": 0}
