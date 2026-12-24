import pytest

from dates import parse_partial_date
from discovery import citation_blocks, is_citation
from text import extract_edition, normalize_title, parse_citation, split_authors, title_score


@pytest.mark.parametrize("text,expected", [
    ("Intro. 2nd ed.", "2"), ("Third Edition", "3"), ("7th ed.", "7"), ("MIT Press, 2001", ""),
])
def test_edition(text, expected):
    assert extract_edition(text) == expected


@pytest.mark.parametrize("text,expected", [
    ("Cormen, Thomas, Charles Leiserson, and Clifford Stein.",
     ["Thomas Cormen", "Charles Leiserson", "Clifford Stein"]),
    ("Rose, D. J., and M. Clark, Jr.", ["D. J. Rose", "M. Clark Jr."]),
    ("White, Ron, et. al.", ["Ron White"]),
    ("Wesson, J.", ["J. Wesson"]),
])
def test_authors(text, expected):
    assert split_authors(text) == expected


def test_parse_citation_with_italic_title():
    text = ("Buy at MIT Press Cormen, Thomas, and Ronald Rivest. Introduction to Algorithms. "
            "2nd ed. Cambridge, MA: MIT Press, 2001. ISBN: 9780262032933.")
    assert parse_citation(text, "Introduction to Algorithms") == {
        "author": ["Thomas Cormen", "Ronald Rivest"], "title": "Introduction to Algorithms",
        "edition": "2", "year": "2001", "isbn_raw": "9780262032933"}


def test_parse_citation_without_italics():
    result = parse_citation("Wesson, J. Tokamaks. 3rd ed. Oxford University Press, 2004. "
                            "ISBN: 978-0-19-850922-6.")
    assert result["author"] == ["J. Wesson"]
    assert result["title"] == "Tokamaks"
    assert result["year"] == "2004"


def test_scraper_blocks_and_filter():
    html = ("<main><p><em>Some Book</em> only</p><ul><li>Doe, Jane. <em>Data Things</em>. 1999."
            "</li><li>ISBN: 0306406152.<br/>Week 2</li></ul></main>")
    found = [t for t, italic in citation_blocks(html) if is_citation(t, italic)]
    assert found == ["Doe, Jane. Data Things. 1999.", "ISBN: 0306406152."]


def test_titles():
    assert normalize_title("The Art of Computing, 2nd Edition") == "art of computing"
    assert title_score("Data Systems", "Data Systems: A Guide") >= 0.9
    assert title_score("Data Systems", "Cooking at Home") < 0.5


@pytest.mark.parametrize("raw,date,precision", [
    ("2016", "2016-01-01", "year"), ("February 2016", "2016-02-01", "month"),
    ("2016-02", "2016-02-01", "month"), ("Feb 3, 2016", "2016-02-03", "day"),
    ("c1999", "1999-01-01", "year"),
])
def test_dates(raw, date, precision):
    assert parse_partial_date(raw)[:2] == (date + "T00:00:00Z", precision)


@pytest.mark.parametrize("raw", ["", "unknown", "2016-13-01", "19xx"])
def test_invalid_dates(raw):
    assert parse_partial_date(raw) == ("", "", "")
