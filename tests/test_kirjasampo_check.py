"""
Unit tests for the Kirjasampo check's parsers, matching and pacing
(app/impl_kirjasampo_check.py). No network, no database: pages are small
captures in tests/fixtures/kirjasampo/.
"""

import os
from types import SimpleNamespace

from app.impl_kirjasampo_check import (
    Pacer,
    _kirjasampo_link,
    parse_person_works,
    parse_search,
    person_name_matches,
    person_search_words,
    search_url,
    titles_match,
)

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures", "kirjasampo")
BASE = "https://www.kirjasampo.fi/fi/kulsa/"


def _page(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as fh:
        return fh.read()


def test_search_url_quotes_the_words():
    assert search_url("Jarkko Laulumaa") == (
        "https://www.kirjasampo.fi/fi/search/kulsa/Jarkko%20Laulumaa")
    assert search_url("Yumeno Kyūsaku").endswith("Yumeno%20Ky%C5%ABsaku")


def test_search_page_gives_people_and_works():
    result = parse_search(_page("search_person.html"))
    assert [(h.title, h.url) for h in result.people] == [(
        "Laulumaa, Jarkko",
        BASE + "http%253A%252F%252Fdata.kirjasampo.fi%252F"
        "actor_Laulumaa%25252C%252BJarkko")]
    assert [h.title for h in result.works] == ["Kadotuksen aika"]
    assert result.works[0].url.endswith("abstractWork_7605259")


def test_search_works_come_from_every_work_group():
    # Novels, poem and short story collections and stories, not people.
    result = parse_search(_page("search_title.html"))
    titles = [h.title for h in result.works]
    assert "Kadotuksen aika" in titles
    assert "Välimeri" in titles  # Runokokoelmat
    assert "Kadotuksen kuilu" in titles  # Novellikokoelmat
    assert "Laulumaa, Jarkko" not in titles
    assert [h.title for h in result.people] == [
        "Laulumaa, Jarkko", "Vitikainen, Vesa"]


def test_search_with_no_hits_is_empty():
    result = parse_search(_page("search_empty.html"))
    assert result.people == [] and result.works == []


def test_person_page_lists_the_works():
    works = parse_person_works(_page("person_page.html"))
    # 16 books and a short story (a saha3 address).
    assert len(works) == 17
    assert "Hedelmällisyyden juhla" in [w.title for w in works]
    assert works[0].title == "Autiotalon arvoitus"
    assert works[0].url == (BASE + "http%253A%252F%252Fdata.kirjasampo.fi"
                            "%252FabstractWork_6849910")
    assert "Verenperintö" not in [w.title for w in works]


def test_titles_match_ignores_case_quotes_and_a_missing_subtitle():
    assert titles_match("Kadotuksen aika", "kadotuksen aika")
    assert titles_match("”Vieras”", "Vieras")
    assert titles_match("Kylmäkorpi",
                        "Kylmäkorpi : Elä ja anna toisten kuolla")
    assert titles_match("Hävitys: Tapauskertomus", "Hävitys")
    assert not titles_match("Kadotuksen aika", "Kadotuksen kansa")
    assert not titles_match("", "")


def test_person_search_words_are_first_name_first():
    assert person_search_words(SimpleNamespace(
        name="Laulumaa, Jarkko", alt_name="Jarkko Laulumaa")) == (
        "Jarkko Laulumaa")
    assert person_search_words(SimpleNamespace(
        name="Rinneoja, Jasu", alt_name=None)) == "Jasu Rinneoja"
    assert person_search_words(SimpleNamespace(
        name="Darlton, Clark", alt_name="")) == "Clark Darlton"
    assert person_search_words(SimpleNamespace(
        name="Vesa-Matti", alt_name=None)) == "Vesa-Matti"


def test_person_name_matches_only_the_same_name():
    person = SimpleNamespace(name="Laulumaa, Jarkko",
                             alt_name="Jarkko Laulumaa")
    assert person_name_matches("Laulumaa, Jarkko", person)
    assert person_name_matches("laulumaa,  jarkko", person)
    assert not person_name_matches("Laulumaa, Jarkko Juhani", person)
    assert not person_name_matches("Eronen, Virpi", person)
    # Only the alt name matches: "Smith, John" is "John Smith".
    assert person_name_matches("Smith, John", SimpleNamespace(
        name="Smith, J.", alt_name="John Smith"))


def test_pacer_waits_a_minute_between_calls():
    now = [1000.0]
    waits = []

    def sleep(seconds):
        waits.append(seconds)
        now[0] += seconds

    pacer = Pacer(60, clock=lambda: now[0], sleep=sleep)
    pacer.wait()  # the first call goes at once
    now[0] += 5  # the call and its handling took 5 s
    pacer.wait()
    now[0] += 90  # a slow item: no extra wait
    pacer.wait()
    assert waits == [55.0]


def test_only_www_kirjasampo_links_are_read():
    def person(*links):
        return SimpleNamespace(links=[SimpleNamespace(link=x) for x in links])

    page = "https://www.kirjasampo.fi/fi/kulsa/kauno%253Aperson_1"
    assert _kirjasampo_link(person(" " + page)) == page
    assert _kirjasampo_link(person(
        "https://kirjasampo.fi.example.org/x",
        "http://localhost/kirjasampo.fi")) is None
