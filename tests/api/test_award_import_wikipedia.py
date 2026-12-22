"""
Unit tests for the Wikipedia wikitable award scraper
(parse_award_wikipedia_table).

Pure logic tests (no network, no database): feed small hand-built wikitable
HTML snippets replicating the real quirks found scraping the actual pages
(a rowspan'd year cell for a jointly-awarded year, footnote markers baked
into cell text, Nobel's irregular two-row header where the header's own
column count doesn't match its data rows) and check the resulting
ScrapedWinner list.
"""

import os
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.impl_award_import import (
    ITEM_WORK,
    WIKIPEDIA_AWARD_CATEGORY,
    WIKIPEDIA_AWARD_SOURCES,
    WIKIPEDIA_TRANSLATED_WORK_AWARDS,
    WikipediaTableSource,
    _collect_wikipedia,
    parse_award_wikipedia_heading_list,
    parse_award_wikipedia_section_lists,
    parse_award_wikipedia_table,
)


def _resp(html: str) -> MagicMock:
    return MagicMock(content=html.encode("utf-8"))


SIMPLE_TABLE = """
<html><body>
<table class="wikitable">
<tr><th>Vuosi</th><th>Kirjailija</th><th>Teos</th><th>Muut ehdokkaat</th></tr>
<tr><td>2001</td><td>Johanna Sinisalo</td><td>Ennen päivänlaskua ei voi</td><td></td></tr>
<tr><td>2002</td><td>Sari Peltoniemi</td><td>Hirvi</td><td></td></tr>
</table>
</body></html>
"""


@patch("app.impl_award_import._get")
def test_simple_four_column_table(mock_get):
    mock_get.return_value = _resp(SIMPLE_TABLE)
    source = WikipediaTableSource(
        url="https://example.invalid/x", match_kind="work",
        author_col=1, title_col=2)
    winners = parse_award_wikipedia_table(source)
    assert [(w.year, w.title, w.author) for w in winners] == [
        (2001, "Ennen päivänlaskua ei voi", "Johanna Sinisalo"),
        (2002, "Hirvi", "Sari Peltoniemi"),
    ]


ROWSPAN_JOINT_YEAR_TABLE = """
<html><body>
<table class="wikitable">
<tr><th>Vuosi</th><th>Palkinnonsaaja</th><th>Teos</th><th>Muut ehdokkaat</th></tr>
<tr><td rowspan="2">1973</td><td>Kirsi Kunnas</td><td>Puupuu ja Kärypoika</td><td></td></tr>
<tr><td>Paavo Rintala</td><td>Uu ja Poikanen</td><td></td></tr>
<tr><td>1974</td><td>Someone Else</td><td>Some Title</td><td></td></tr>
</table>
</body></html>
"""


@patch("app.impl_award_import._get")
def test_rowspan_joint_year_row_inherits_pending_year(mock_get):
    # The second 1973 row has only 3 cells (missing the rowspan'd year
    # cell), so its real columns are shifted left by one relative to the
    # 4-cell header/full-row shape.
    mock_get.return_value = _resp(ROWSPAN_JOINT_YEAR_TABLE)
    source = WikipediaTableSource(
        url="https://example.invalid/x", match_kind="work",
        author_col=1, title_col=2)
    winners = parse_award_wikipedia_table(source)
    assert [(w.year, w.title, w.author) for w in winners] == [
        (1973, "Puupuu ja Kärypoika", "Kirsi Kunnas"),
        (1973, "Uu ja Poikanen", "Paavo Rintala"),
        (1974, "Some Title", "Someone Else"),
    ]


FOOTNOTE_AND_TRAILING_PUNCTUATION_TABLE = """
<html><body>
<table class="wikitable">
<tr><th>Vuosi</th><th>Kirjailija</th><th>Teos</th></tr>
<tr><td>2026 <sup>[27]</sup></td><td>Mirjam Polkunen:</td><td>Some Title <sup>[63]</sup></td></tr>
</table>
</body></html>
"""


@patch("app.impl_award_import._get")
def test_footnotes_and_trailing_punctuation_are_stripped(mock_get):
    mock_get.return_value = _resp(FOOTNOTE_AND_TRAILING_PUNCTUATION_TABLE)
    source = WikipediaTableSource(
        url="https://example.invalid/x", match_kind="work",
        author_col=1, title_col=2)
    winners = parse_award_wikipedia_table(source)
    assert len(winners) == 1
    assert winners[0].year == 2026
    assert winners[0].author == "Mirjam Polkunen"
    assert winners[0].title == "Some Title"


# Nobel-shaped table: a two-row header (row 0 has 4 cells, row 1 - the
# "Image | Name" sub-header - has 2), then 5-cell data rows (an empty
# leading "image" cell), a rowspan'd joint year, and a "Not awarded" gap
# whose continuation rows have only a single (year) cell.
NOBEL_SHAPED_TABLE = """
<html><body>
<table class="wikitable">
<tr><th>Year</th><th>Laureate</th><th>Country</th><th>Citation</th></tr>
<tr><th>Image</th><th>Name</th></tr>
<tr><td>1901</td><td></td><td>Sully Prudhomme (1839-1907)</td><td>France</td><td>"citation"</td></tr>
<tr><td rowspan="2">1904</td><td></td><td>Frédéric Mistral (1830-1914)</td><td>France</td><td>"citation"</td></tr>
<tr><td></td><td>José Echegaray (1832-1916)</td><td>Spain</td><td>"citation"</td></tr>
<tr><td>1940</td><td colspan="4">Not awarded</td></tr>
<tr><td>1941</td></tr>
<tr><td>1949</td><td></td><td>William Faulkner (1897-1962)</td><td>United States</td><td>"citation"</td></tr>
</table>
</body></html>
"""


@patch("app.impl_award_import._get")
def test_nobel_shaped_table_with_joint_year_and_not_awarded_gap(mock_get):
    mock_get.return_value = _resp(NOBEL_SHAPED_TABLE)
    source = WikipediaTableSource(
        url="https://example.invalid/nobel", match_kind="person",
        name_col=2, skip_rows=2)
    winners = parse_award_wikipedia_table(source)
    # 1940/1941 (no laureate at all) must be silently skipped; the lifespan
    # suffix must be stripped from each name.
    assert [(w.year, w.title) for w in winners] == [
        (1901, "Sully Prudhomme"),
        (1904, "Frédéric Mistral"),
        (1904, "José Echegaray"),
        (1949, "William Faulkner"),
    ]
    assert all(w.author == "" for w in winners)


TRAILING_MISSING_COLUMN_TABLE = """
<html><body>
<table class="wikitable">
<tr><th>Vuosi</th><th>Tekijä</th><th>Novelli</th><th>Julkaistu</th><th>Lisätietoa</th></tr>
<tr><td>2023</td><td>Hanna-Kaisa Kärpinlehto</td><td>Asuttajat</td><td></td><td></td></tr>
<tr><td>2024</td><td>Anssi Vartiainen</td><td>Patinamorsian</td><td></td></tr>
</table>
</body></html>
"""


@patch("app.impl_award_import._get")
def test_row_missing_an_unused_trailing_column_is_not_treated_as_a_rowspan_continuation(mock_get):
    # Regression: the newest entry on the real Portti page has no
    # "Lisätietoa" cell filled in yet, so its row has one fewer cell than
    # every other row - by cell-count alone this looks identical to a
    # rowspan continuation (which is also short by one cell), but here
    # nothing has a rowspan at all, and the missing cell is an unused
    # trailing column, not the leading year cell. Wrongly treating this as
    # a continuation would misread "2024" as the year cell shifted out and
    # try to reuse the previous row's year (2023) instead.
    mock_get.return_value = _resp(TRAILING_MISSING_COLUMN_TABLE)
    source = WikipediaTableSource(
        url="https://example.invalid/x", match_kind="short",
        author_col=1, title_col=2)
    winners = parse_award_wikipedia_table(source)
    assert [(w.year, w.title, w.author) for w in winners] == [
        (2023, "Asuttajat", "Hanna-Kaisa Kärpinlehto"),
        (2024, "Patinamorsian", "Anssi Vartiainen"),
    ]


BOOKER_SHAPED_TABLE = """
<html><body>
<table class="wikitable sortable mw-collapsible">
<tr><th>Year</th><th>Author</th><th>Title</th><th>Genre(s)</th><th>Country</th></tr>
<tr><th>1973</th><td>J. G. Farrell <sup>[68]</sup></td><td>The Siege of Krishnapur</td><td>Literary fiction</td><td>ENG</td></tr>
<tr><th rowspan="2">1974</th><td>Nadine Gordimer <sup>[69]</sup></td><td>The Conservationist</td><td>Literary fiction</td><td>ZAF</td></tr>
<tr><td>Stanley Middleton <sup>[70]</sup></td><td>Holiday</td><td>Literary fiction</td><td>ENG</td></tr>
<tr><th>2026</th><td>Shortlist announced on 22 September</td></tr>
</table>
</body></html>
"""


@patch("app.impl_award_import._get")
def test_booker_shaped_table_with_th_year_cells_and_unannounced_future_row(mock_get):
    # Regression: unlike every other configured table, Booker's year column
    # uses <th> cells (not <td>) for both the header row and each data row's
    # year - the generic cells = row.find_all(["td", "th"]) already handles
    # this, but nothing else exercised a <th> data cell before. The trailing
    # 2026 "shortlist announced" row has no title cell at all and must be
    # silently skipped, not misread as a rowspan continuation of 1974.
    mock_get.return_value = _resp(BOOKER_SHAPED_TABLE)
    source = WikipediaTableSource(
        url="https://example.invalid/booker", match_kind="work",
        author_col=1, title_col=2)
    winners = parse_award_wikipedia_table(source)
    assert [(w.year, w.title, w.author) for w in winners] == [
        (1973, "The Siege of Krishnapur", "J. G. Farrell"),
        (1974, "The Conservationist", "Nadine Gordimer"),
        (1974, "Holiday", "Stanley Middleton"),
    ]


@patch("app.impl_award_import._get")
def test_missing_wikitable_returns_empty_list(mock_get):
    mock_get.return_value = _resp("<html><body>no tables here</body></html>")
    source = WikipediaTableSource(
        url="https://example.invalid/x", match_kind="work",
        author_col=1, title_col=2)
    assert parse_award_wikipedia_table(source) == []


# Modern Wikipedia wraps each heading in a <div class="mw-heading">, with
# the <ul> as that div's sibling (with a <p> or two often in between) - not
# a sibling of the heading tag itself, as an older/simpler layout would be.
HEADING_LIST_PAGE = """
<html><body><div class="mw-parser-output">
<div class="mw-heading mw-heading2"><h2 id="Toiminta">Toiminta</h2></div>
<p>Some unrelated paragraph.</p>
<div class="mw-heading mw-heading2"><h2 id="Kosmoskynä-palkinto">Kosmoskynä-palkinto</h2></div>
<p>Intro paragraph before the list.</p>
<ul>
<li>1985: Kari Mäentaka</li>
<li>1987: Tom Ölander</li>
<li>1996: Turun science fiction -seura</li>
<li>2018 <sup>[9]</sup>: Jukka Halme</li>
</ul>
<div class="mw-heading mw-heading2"><h2 id="Lähteet">Lähteet</h2></div>
<ul><li>Some unrelated reference, not part of the award list.</li></ul>
</div></body></html>
"""


@patch("app.impl_award_import._get")
def test_heading_list_reads_only_its_own_sections_list(mock_get):
    mock_get.return_value = _resp(HEADING_LIST_PAGE)
    source = WikipediaTableSource(
        url="https://example.invalid/x", match_kind="person",
        layout="heading_list", heading_id="Kosmoskynä-palkinto")
    winners = parse_award_wikipedia_heading_list(source)
    assert [(w.year, w.title) for w in winners] == [
        (1985, "Kari Mäentaka"),
        (1987, "Tom Ölander"),
        (1996, "Turun science fiction -seura"),
        (2018, "Jukka Halme"),
    ]


@patch("app.impl_award_import._get")
def test_heading_list_missing_heading_returns_empty_list(mock_get):
    mock_get.return_value = _resp(HEADING_LIST_PAGE)
    source = WikipediaTableSource(
        url="https://example.invalid/x", match_kind="person",
        layout="heading_list", heading_id="No-Such-Heading")
    assert parse_award_wikipedia_heading_list(source) == []


NEWBERY_EXCERPT = os.path.join(os.path.dirname(__file__), "..", "fixtures",
                               "awards", "newbery_medal_excerpt.html")


@patch("app.impl_award_import._get")
def test_newbery_keeps_the_medal_and_leaves_out_honor_books(mock_get):
    # Captured from the real page: one table of the Medal winner and the
    # year's Honor books, the year rowspan'd over them ("Year | Author |
    # Book | Award").
    with open(NEWBERY_EXCERPT, encoding="utf-8") as fh:
        mock_get.return_value = _resp(fh.read())
    winners = parse_award_wikipedia_table(
        WIKIPEDIA_AWARD_SOURCES["Newbery-mitali"])
    assert [(w.year, w.title, w.author) for w in winners] == [
        (1922, "The Story of Mankind", "Hendrik Willem van Loon"),
        (2026, "All the Blues in the Sky", "Renée Watson"),
    ]
    assert WIKIPEDIA_AWARD_CATEGORY["Newbery-mitali"] == "Paras nuortenkirja"


BLOGISTANIA_EXCERPT = os.path.join(
    os.path.dirname(__file__), "..", "fixtures", "awards",
    "blogistania_excerpt.html")
BLOGISTANIA = "Blogistanian kirjallisuuspalkinnot"


def _blogistania_sections(mock_get):
    with open(BLOGISTANIA_EXCERPT, encoding="utf-8") as fh:
        mock_get.return_value = _resp(fh.read())
    return parse_award_wikipedia_section_lists(
        WIKIPEDIA_AWARD_SOURCES[BLOGISTANIA])


@patch("app.impl_award_import._get")
def test_blogistania_reads_one_list_per_category(mock_get):
    # Captured from the real page: "YYYY - Author: <i>Title</i> (Publisher)"
    # bullet lists under h3 headings; the Tieto (non-fiction) list is left
    # out.
    sections = _blogistania_sections(mock_get)
    assert [(label, cat) for label, cat, _ in sections] == [
        ("Finlandia", "Paras romaani"),
        ("Globalia", "Paras ulkomainen romaani"),
        ("Kuopus", "Paras lasten- tai nuortenkirja"),
    ]
    finlandia = sections[0][2]
    # "Anni Kytömäk<span></span>i" is one name, the footnote is dropped and
    # the subtitle stays in the title.
    assert [(w.year, w.title, w.author) for w in finlandia] == [
        (2011, "Kätilö", "Katja Kettu"),
        (2014, "Kultarinta", "Anni Kytömäki"),
        (2022, "Hävitys: Tapauskertomus", "Iida Rauma"),
    ]


@patch("app.impl_award_import._get")
def test_blogistania_series_prefix_gives_an_alt_title(mock_get):
    globalia = _blogistania_sections(mock_get)[1][2]
    assert [(w.year, w.title, w.author, w.alt_title) for w in globalia] == [
        (2011, "Vieras kartanossa", "Sarah Waters", None),
        (2023, "Murhabotin päiväkirjat 1) Hälytystila", "Martha Wells",
         "Hälytystila"),
    ]


@patch("app.impl_award_import._get")
def test_blogistania_joint_winners_and_co_authors(mock_get):
    # Two winners in one year are joined with "ja"; co-authors with "&".
    kuopus = _blogistania_sections(mock_get)[2][2]
    assert [(w.year, w.title, w.author) for w in kuopus] == [
        (2013, "Vain pahaa unta", "Aino Tietäväinen & Ville Tietäväinen"),
        (2018, "Kolmas sisar", "Magdalena Hai"),
        (2018, "Maresin voima", "Maria Turtschaninoff"),
        (2024, "Poika ullakolla, poika kellarissa",
         "Salla Simukka & JP Ahonen"),
        (2024, "Meren koskettamat", "Leena Paasio"),
        (2025, "Sydän vasta puolillaan", "Nora Dåsnes"),
        (2025, "Sulamispiste", "Annukka Salama"),
    ]


def test_blogistania_matches_finnish_edition_titles():
    # Globalia and part of Kuopus are translations listed by their Finnish
    # title.
    assert BLOGISTANIA in WIKIPEDIA_TRANSLATED_WORK_AWARDS


@patch("app.impl_award_import._get")
def test_collect_wikipedia_gives_one_group_per_section(mock_get):
    with open(BLOGISTANIA_EXCERPT, encoding="utf-8") as fh:
        mock_get.return_value = _resp(fh.read())
    errors = []
    collected = _collect_wikipedia(SimpleNamespace(name=BLOGISTANIA), errors)
    assert errors == []
    assert [(item_type, cat, label, len(winners))
            for item_type, cat, label, winners in collected] == [
        (ITEM_WORK, "Paras romaani", "Finlandia", 3),
        (ITEM_WORK, "Paras ulkomainen romaani", "Globalia", 2),
        (ITEM_WORK, "Paras lasten- tai nuortenkirja", "Kuopus", 7),
    ]


@patch("app.impl_award_import._get")
def test_section_lists_missing_heading_is_skipped(mock_get):
    mock_get.return_value = _resp(HEADING_LIST_PAGE)
    source = WikipediaTableSource(
        url="https://example.invalid/x", match_kind="work",
        layout="section_lists", heading_tag="h3",
        sections=[("No-Such-Heading", "Paras romaani")])
    assert parse_award_wikipedia_section_lists(source) == [
        ("No-Such-Heading", "Paras romaani", [])]


KALEVI_JANTTI_EXCERPT = os.path.join(
    os.path.dirname(__file__), "..", "fixtures", "awards",
    "kalevi_jantti_excerpt.html")
KALEVI_JANTTI = "Kalevi Jäntin palkinto"


@patch("app.impl_award_import._get")
def test_kalevi_jantti_pairs_the_lines_of_author_and_title_cells(mock_get):
    # Captured from the real page: one row per year, a joint year's authors
    # and books on lines (<br>) of their own.
    with open(KALEVI_JANTTI_EXCERPT, encoding="utf-8") as fh:
        mock_get.return_value = _resp(fh.read())
    winners = parse_award_wikipedia_table(
        WIKIPEDIA_AWARD_SOURCES[KALEVI_JANTTI])
    assert [(w.year, w.title, w.author) for w in winners] == [
        # one author, the books wrapped onto two lines
        (1944, "Nuoruus sumussa", "Olavi Siippainen"),
        (1944, "Loppuun saakka", "Olavi Siippainen"),
        (1944, "Suuntana läntinen", "Olavi Siippainen"),
        # 1957: "ei jaettu"
        (1962, "Lakeus", "Väinö Kirstinä"),
        (1962, "Huomenta kaupunki", "Pentti Konttinen"),
        # two books by the second author
        (1987, "Valon nälkä", "Tiina Kaila"),
        (1987, "Yhden yön pysäkki", "Rosa Liksom"),
        (1987, "Unohdettu vartti", "Rosa Liksom"),
        (1993, "Pohjan hovi", "Jari Tervo"),
        (1993, "Älä maksa lautturille", "Maarit Verronen"),
        # 1995: given for the authors' whole output, no book named
        (2012, "Keisarin tie", "Lassi Hyvärinen"),
        (2012, "Teemestarin kirja", "Emmi Itäranta"),
        (2012, "Väylä", "Mikko Myllylahti"),
        (2013, "Pihkatappi", "Antti Heikkinen"),
        (2013, "Mustat paperit", "Maija Muinonen"),
        (2013, "Galtbystä länteen", "Leena Parkkinen"),
        (2026, "Mola Mola", "Laura Airola"),
        (2026, "Epifania", "Klaus Maunuksela"),
        (2026, "Poissaoloharjoituksia", "Jonne Haapala"),
        (2026, "Retiisisilmä", "Tiia Ketola"),
    ]


UNPAIRED_LINES_TABLE = """
<html><body>
<table class="wikitable">
<tr><th>Vuosi</th><th>Kirjailija</th><th>Teos</th></tr>
<tr><td>2001</td><td>Aino Aalto<br>Bertta Berg</td><td><i>Yksi</i>, <i>Kaksi</i></td></tr>
</table>
</body></html>
"""


@patch("app.impl_award_import._get")
def test_title_lines_that_do_not_pair_with_authors_list_every_author(mock_get):
    # Whose book it is cannot be told: "&" lets the matcher accept either.
    mock_get.return_value = _resp(UNPAIRED_LINES_TABLE)
    winners = parse_award_wikipedia_table(WikipediaTableSource(
        url="https://example.invalid/x", match_kind="work",
        author_col=1, title_col=2, cell_lines=True))
    assert [(w.year, w.title, w.author) for w in winners] == [
        (2001, "Yksi", "Aino Aalto & Bertta Berg"),
        (2001, "Kaksi", "Aino Aalto & Bertta Berg"),
    ]
