"""Stage 'clean': ISBN cleaning, missing-value policy, deduplication, rejected rows.
Missing values are never guessed: they stay empty."""
import re

from discovery import COLUMNS
from isbn import clean_isbn, to_isbn13
from text import normalize_title
from utils import ChangeLog, log, read_csv, write_csv

ITEM_COLUMNS = COLUMNS + ["cited_isbn13"]
ARTICLE = re.compile(r"[“\"].+[”\"].*(\bno\.|\bvol\.|\bpp\.|Journal|Proceedings)")


def run(cfg):
    frame = read_csv(cfg["paths"]["interim"] / "ocw_citations.csv")
    changes, rows, rejected = ChangeLog("clean_citations"), [], []
    for row in frame.to_dict("records"):
        raw = row["cited_isbn_raw"]
        row["cited_isbn13"] = to_isbn13(raw) if raw else ""
        if raw and not row["cited_isbn13"]:
            changes.add("cited_isbn13", "invalid check digit or length: left empty", raw, "")
        elif raw:
            if len(clean_isbn(raw)) == 10:
                changes.add("cited_isbn13", "ISBN-10 converted to ISBN-13", raw, row["cited_isbn13"])
            elif raw != row["cited_isbn13"]:
                changes.add("cited_isbn13", "hyphens and spaces removed", raw, row["cited_isbn13"])
        rows.append(row)

    # Within one course keep one row per book; the most complete citation wins.
    rows.sort(key=lambda r: (r["course_id"], not r["cited_title"], not r["cited_author"], r["item_id"]))
    seen, kept = set(), []
    for row in rows:
        title, isbn = normalize_title(row["cited_title"]), row["cited_isbn13"]
        key = ((row["course_id"], isbn) if isbn else
               (row["course_id"], title, row["cited_author"].lower(), row["cited_edition"]))
        if not isbn and not title:
            reason = "no_title_and_no_valid_isbn"
        elif not isbn and ARTICLE.search(row["raw_citation"]):
            reason = "article_not_a_book"
        elif key in seen:
            reason = "duplicate_in_course"
        else:
            seen.add(key)
            kept.append(row)
            continue
        rejected.append({**row, "reject_reason": reason})
    kept.sort(key=lambda r: r["item_id"])
    write_csv(kept, cfg["paths"]["interim"] / "ocw_items.csv", ITEM_COLUMNS)
    write_csv(rejected, cfg["paths"]["rejected"] / "citations_rejected.csv",
              ITEM_COLUMNS + ["reject_reason"])
    changes.save(cfg)
    log.info("clean: %d raw = %d kept + %d rejected", len(frame), len(kept), len(rejected))
