"""Partial publication dates with an explicit format list and a precision column."""
import re
from datetime import datetime

FORMATS = [("%Y-%m-%d", "day"), ("%B %d, %Y", "day"), ("%b %d, %Y", "day"),
           ("%d %B %Y", "day"), ("%d %b %Y", "day"), ("%Y-%m", "month"),
           ("%B %Y", "month"), ("%b %Y", "month"), ("%B, %Y", "month"), ("%Y", "year")]


def parse_partial_date(value):
    """Return (utc_timestamp, precision, year); all '' if the date is missing or invalid.
    Unknown month/day are filled with 01 and the precision says which parts are real."""
    text = re.sub(r"^(?:c|©)\s*(?=\d{4})|[\[\]?]", "", str(value).strip()).rstrip(". ")
    for pattern, precision in FORMATS:
        try:
            parsed = datetime.strptime(text, pattern)
        except ValueError:
            continue
        return f"{parsed:%Y-%m-%d}T00:00:00Z", precision, str(parsed.year)
    return "", "", ""
