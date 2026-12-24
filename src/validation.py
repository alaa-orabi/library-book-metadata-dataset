"""Stage 'validate': checks with a pass/fail report."""
from datetime import datetime, timezone

from isbn import isbn13_is_valid
from utils import log, read_csv, write_csv


def checks(cfg):
    """Return a list of (check name, failing rows)."""
    paths = cfg["paths"]
    interim = paths["interim"]
    books = read_csv(interim / "books.csv")
    links = read_csv(interim / "course_books.csv")
    authors = read_csv(interim / "book_authors.csv")
    categories = read_csv(interim / "book_categories.csv")
    raw = read_csv(interim / "ocw_citations.csv")
    rejected = read_csv(paths["rejected"] / "citations_rejected.csv")
    api = sum(len(read_csv(interim / f"{n}_books.csv")) for n in ("openlibrary", "google"))
    used = len(read_csv(interim / "api_records_used.csv"))
    dropped = len(read_csv(paths["rejected"] / "api_records_rejected.csv"))
    ids = set(books["book_id"])
    low, high = cfg["dates"]["min_year"], datetime.now(timezone.utc).year
    courses = links["course_id"].nunique()

    def bad(frame, mask, key="book_id"):
        return list(frame.loc[mask.astype(bool), key])

    def isbn_bad(value):
        return value != "" and not isbn13_is_valid(value)

    linked = links[links["book_id"] != ""]
    return [
        ("book ISBN-13 check digits are valid", bad(books, books["isbn13"].map(isbn_bad))),
        ("cited ISBN-13 check digits are valid",
         bad(links, links["cited_isbn13"].map(isbn_bad), "item_id")),
        ("publication year is not in the future or implausibly old",
         bad(books, books["publication_year"].map(
             lambda x: x != "" and not low <= int(x) <= high))),
        ("every reading-list item is resolved or flagged",
         bad(links, ~(((links["status"] == "resolved") & (links["book_id"] != ""))
                      | ((links["status"] == "flagged") & (links["flag_reason"] != ""))),
             "item_id")),
        ("book_id is unique", bad(books, books["book_id"].duplicated())),
        ("item_id is unique", bad(links, links["item_id"].duplicated(), "item_id")),
        ("every linked book_id exists in books",
         bad(linked, ~linked["book_id"].isin(ids), "item_id")),
        ("every author and category row has a book",
         bad(authors, ~authors["book_id"].isin(ids))
         + bad(categories, ~categories["book_id"].isin(ids))),
        ("every book has a title", bad(books, books["title"] == "")),
        ("date precision matches the date",
         bad(books, (books["pub_date_utc"] == "") != (books["pub_date_precision"] == ""))),
        ("citation rows reconcile (raw = final + rejected)",
         [] if len(raw) == len(links) + len(rejected)
         else [f"{len(raw)}!={len(links)}+{len(rejected)}"]),
        ("API record rows reconcile (raw = used + rejected)",
         [] if api == used + dropped else [f"{api}!={used}+{dropped}"]),
        ("number of courses is within the configured range",
         [] if cfg["validation"]["min_courses"] <= courses <= cfg["validation"]["max_courses"]
         else [f"courses_with_items={courses}"]),
    ]


def run(cfg):
    results = checks(cfg)
    lines = ["# Validation report", "", "| name | passed | failing_rows |", "|---|---|---|"]
    for name, failing in results:
        shown = ", ".join(map(str, failing[:10])) + (" ..." if len(failing) > 10 else "")
        lines.append(f"| {name} | {'FAIL' if failing else 'PASS'} | {len(failing)} {shown} |")
        if failing:
            log.warning("validation failed: %s (%d)", name, len(failing))
    path = cfg["paths"]["reports"] / "validation_report.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    log.info("validate: %d/%d checks passed", sum(not f for _, f in results), len(results))
