"""Text features: citation splitting, author names, edition numbers, title matching."""
import re
import unicodedata
from difflib import SequenceMatcher

ORDINALS = {w: i for i, w in enumerate(
    "first second third fourth fifth sixth seventh eighth ninth tenth "
    "eleventh twelfth".split(), 1)}
EDITION = re.compile(
    r"\b(?:(\d{1,2})\s*(?:st|nd|rd|th)|(" + "|".join(ORDINALS) + r"))\.?\s+"
    r"(?:(?:international|revised)\s+)?(?:edition\b|edn\b\.?|ed\b\.?)", re.I)
ISBN = re.compile(
    r"(?:ISBN(?:-1[03])?\s*:?\s*|\b(?=97[89]))([0-9][0-9\- ]{8,15}[0-9Xx])", re.I)
YEAR = re.compile(r"\b(1[5-9]\d\d|20\d\d)\b")
NAME_SUFFIX = re.compile(r"^(jr|sr|ii|iii|iv)\.?$", re.I)


def squash(text):
    return re.sub(r"\s+", " ", str(text)).strip()


def extract_edition(text):
    match = EDITION.search(str(text))
    if not match:
        return ""
    return str(int(match.group(1))) if match.group(1) else str(ORDINALS[match.group(2).lower()])


def normalize_title(title):
    text = unicodedata.normalize("NFKD", str(title))
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    text = EDITION.sub(" ", text).replace("&", " and ")
    text = squash(re.sub(r"[^a-z0-9+#]+", " ", text))
    return re.sub(r"^(the|a|an) ", "", text)


def title_score(a, b):
    """Similarity 0-1. A title without its subtitle also counts, slightly lower."""
    full_a, full_b = normalize_title(a), normalize_title(b)
    if not full_a or not full_b:
        return 0.0
    score = SequenceMatcher(None, full_a, full_b).ratio()
    main_a = normalize_title(str(a).split(":")[0])
    main_b = normalize_title(str(b).split(":")[0])
    if main_a and main_b:
        score = max(score, SequenceMatcher(None, main_a, main_b).ratio() * 0.95)
    return round(score, 3)


def last_names(authors):
    names = set()
    for author in authors:
        words = [w for w in normalize_title(author).split() if not NAME_SUFFIX.match(w)]
        if words:
            names.add(words[-1])
    return names


def split_authors(text):
    """'Last, First, First Last, and First Last' -> ['First Last', ...]."""
    text = squash(text).strip(" ,;:")
    text = re.sub(r",?\s*\bet\.?\s*al\b\.?|\(eds?\.?\)|,\s*eds?\.$", "", text, flags=re.I)
    text = text.strip(" ,;:")
    if not re.search(r"\b(?:[A-Z]|[JS]r)\.$", text):
        text = text.rstrip(".")
    text = re.sub(r",?\s+(?:and|&)\s+|;\s*", ", ", text)
    merged = []
    for part in (p.strip() for p in text.split(",") if p.strip()):
        if NAME_SUFFIX.match(part) and merged:
            merged[-1] += " " + part
        else:
            merged.append(part)
    # "Last, First": the first piece is a single surname followed by given names
    if len(merged) > 1 and " " not in merged[0]:
        merged = [f"{merged[1]} {merged[0]}"] + merged[2:]
    return merged


def parse_citation(citation, italic_title=""):
    """Split free text into author(s), title, edition, year and ISBN."""
    text = squash(re.sub(r"Buy at (?:MIT Press|Amazon)", "", str(citation)))
    text = re.sub(r"^\s*\[?[A-Z&]{2,6}\]?\s*=\s*", "", text)
    text = re.sub(r"^.*?\b(?:textbooks?|text) (?:is|for this (?:class|course) is):?\s+", "",
                  text, flags=re.I)
    isbn_match = ISBN.search(text)
    isbn_raw = isbn_match.group(1).strip() if isbn_match else ""
    body = squash(ISBN.sub(" ", text))
    years = YEAR.findall(body)
    title, author_text = squash(italic_title).strip(" .,:"), ""
    possessive = re.match(r"^([A-Z][\w.\- ]+?)[’']s\s+(.+)", body)
    if title and title in body:
        author_text = body.split(title)[0]
        if possessive:
            author_text = possessive.group(1)
    elif possessive:
        author_text = possessive.group(1)
        title = title or re.split(r",|\.\s", possessive.group(2))[0]
    else:
        # the author block ends at the first period that is not an initial
        match = re.match(
            r"^(.+?(?:(?<![A-Z])\.|\b[A-Z]\.(?=\s+[A-Z][a-z]{2,})))\s+(.*)$", body)
        if match:
            author_text = match.group(1)
            title = title or re.split(r"(?<![A-Z])\.\s|\?\s", match.group(2))[0]
    author_text = re.split(r"[“\"]|\b[Cc]hapters?\b", author_text)[0]
    return {
        "author": split_authors(author_text) if author_text.strip() else [],
        "title": EDITION.sub("", title).strip(" .,:;“”\""),
        "edition": extract_edition(text),
        "year": years[-1] if years else "",
        "isbn_raw": isbn_raw,
    }
