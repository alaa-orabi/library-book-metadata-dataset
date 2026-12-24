"""ISBN helper: clean, verify check digits, convert ISBN-10 to ISBN-13."""
import re


def clean_isbn(text):
    return re.sub(r"[^0-9X]", "", str(text).upper())


def isbn10_is_valid(isbn):
    if not re.fullmatch(r"\d{9}[\dX]", isbn):
        return False
    total = sum((10 - i) * (10 if c == "X" else int(c)) for i, c in enumerate(isbn))
    return total % 11 == 0


def isbn13_check_digit(first12):
    total = sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(first12))
    return str((10 - total % 10) % 10)


def isbn13_is_valid(isbn):
    return (bool(re.fullmatch(r"97[89]\d{10}", isbn))
            and isbn13_check_digit(isbn[:12]) == isbn[12])


def isbn10_to_13(isbn10):
    core = "978" + isbn10[:9]
    return core + isbn13_check_digit(core)


def to_isbn13(text):
    """Return the valid ISBN-13 for any written form, or '' if it is invalid."""
    isbn = clean_isbn(text)
    if isbn13_is_valid(isbn):
        return isbn
    if isbn10_is_valid(isbn):
        return isbn10_to_13(isbn)
    return ""
