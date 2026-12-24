import pytest

from isbn import isbn10_is_valid, isbn10_to_13, isbn13_is_valid, to_isbn13


@pytest.mark.parametrize("written,expected", [
    ("9780262033848", "9780262033848"),
    ("978-0-262-03384-8", "9780262033848"),
    ("0262032937", "9780262032933"),
    ("0-201-53377-4", "9780201533774"),
    ("080442957X", "9780804429573"),
    ("080442957x", "9780804429573"),
    ("9780262033849", ""),   # wrong check digit
    ("0262032938", ""),      # wrong check digit
    ("12345", ""),
    ("", ""),
])
def test_to_isbn13(written, expected):
    assert to_isbn13(written) == expected


def test_helpers():
    assert isbn10_is_valid("0306406152")
    assert isbn10_to_13("0306406152") == "9780306406157"
    assert isbn13_is_valid("9780306406157")
    assert not isbn13_is_valid("9770306406158")
