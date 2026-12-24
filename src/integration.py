"""Stage 'integrate': attach books to reading-list items (ISBN first, then title)."""
import hashlib

import pandas as pd

from ingestion import COLUMNS as API_COLUMNS
from text import last_names, normalize_title, title_score
from utils import SEP, ChangeLog, log, read_csv, write_csv

LINK_COLUMNS = ["item_id", "course_id", "course_title", "source_url", "raw_file", "raw_citation",
                "cited_author", "cited_title", "cited_edition", "cited_year", "cited_isbn_raw",
                "cited_isbn13", "book_id", "match_method", "match_score", "status", "flag_reason"]
BOOK_COLUMNS = ["book_id", "isbn13", "title", "authors", "edition", "pub_date_utc",
                "pub_date_precision", "publication_year", "language", "categories", "page_count",
                "availability", "sources", "openlibrary_id", "google_id",
                "openlibrary_raw_file", "google_raw_file"]
REVIEW_COLUMNS = ["item_id", "cited_title", "cited_author", "candidate_id", "source",
                  "candidate_title", "candidate_authors", "title_score", "author_agrees",
                  "decision"]
PRECISION_RANK = {"day": 3, "month": 2, "year": 1, "": 0}


def judge(item, record, matching, decision):
    """Return (accepted, score, author_agrees) for a title-search candidate."""
    score = title_score(item["cited_title"], record["title"])
    agrees = bool(last_names(item["cited_author"].split(SEP))
                  & last_names(record["authors"].split(SEP)))
    conflict = (item["cited_edition"] and record["edition"]
                and item["cited_edition"] != record["edition"])
    automatic = score >= matching["accept_threshold"] and agrees and not conflict
    return decision == "accept" or (automatic and decision != "reject"), score, agrees


def first_value(records, column):
    return next((r[column] for r in records if r[column]), "")


def merged_list(records, column):
    values = [v for r in records for v in r[column].split(SEP) if v]
    return list({v.lower(): v for v in values}.values())


def build_book(item, method, records):
    """Combine the chosen Open Library and/or Google Books record into one book."""
    records = sorted(records, key=lambda r: r["source"] != "openlibrary")
    isbn = first_value(records, "isbn13")
    title = first_value(records, "title")
    authors = first_value(records, "authors")
    key = f"{normalize_title(title)}|{authors.lower()}|{item['cited_edition']}"
    dated = max(records, key=lambda r: PRECISION_RANK[r["pub_date_precision"]])
    by_source = {r["source"]: r for r in records}
    library, google = by_source.get("openlibrary", {}), by_source.get("google_books", {})
    languages = merged_list(records[::-1], "languages")  # Google gives the edition language
    edition = first_value(records, "edition")
    if method == "isbn" or not edition:
        edition = item["cited_edition"] or edition
    return {
        "book_id": isbn or "NOISBN-" + hashlib.sha1(key.encode()).hexdigest()[:12],
        "isbn13": isbn, "title": title, "authors": authors, "edition": edition,
        "pub_date_utc": dated["pub_date_utc"],
        "pub_date_precision": dated["pub_date_precision"],
        "publication_year": dated["publication_year"],
        "language": languages[0] if languages else "",
        "categories": SEP.join(merged_list(records, "categories")),
        "page_count": first_value(records, "page_count"),
        "availability": first_value(records[::-1], "availability"),
        "sources": SEP.join(r["source"] for r in records),
        "openlibrary_id": library.get("candidate_id", ""),
        "google_id": google.get("candidate_id", ""),
        "openlibrary_raw_file": library.get("raw_file", ""),
        "google_raw_file": google.get("raw_file", "")}


def run(cfg):
    paths, matching = cfg["paths"], cfg["matching"]
    items = read_csv(paths["interim"] / "ocw_items.csv").to_dict("records")
    library = read_csv(paths["interim"] / "openlibrary_books.csv")
    google = read_csv(paths["interim"] / "google_books.csv")
    candidates = library.to_dict("records") + google.to_dict("records")
    decisions = {}
    if paths["review_decisions"].exists():
        for row in read_csv(paths["review_decisions"]).to_dict("records"):
            decisions[(row["item_id"], row["candidate_id"])] = row["decision"].strip().lower()

    by_item = {}
    for number, record in enumerate(candidates):
        by_item.setdefault(record["item_id"], []).append((number, record))

    books, links, review, used = {}, [], [], set()
    changes = ChangeLog("integrate")
    for item in items:
        found = by_item.get(item["item_id"], [])
        chosen = [(n, r) for n, r in found if r["query_type"] == "isbn"]
        method, score, flag, book_id, doubtful = "isbn", "", "", "", False
        if not chosen:
            method, best = "title", {}
            for number, record in found:
                decision = decisions.get((item["item_id"], record["candidate_id"]), "")
                accepted, value, agrees = judge(item, record, matching, decision)
                if decision or (not accepted and value >= matching["review_threshold"]):
                    doubtful = True
                    review.append([item["item_id"], item["cited_title"], item["cited_author"],
                                   record["candidate_id"], record["source"], record["title"],
                                   record["authors"], value, agrees, decision])
                if accepted:
                    rank = (decision == "accept", value,
                            record["publication_year"] == item["cited_year"],
                            bool(record["isbn13"]))
                    if record["source"] not in best or rank > best[record["source"]][0]:
                        best[record["source"]] = (rank, number, record)
            chosen = [(number, record) for _, number, record in best.values()]
            if chosen:
                score = max(title_score(item["cited_title"], r["title"]) for _, r in chosen)
        if chosen:
            book = build_book(item, method, [r for _, r in chosen])
            book_id = book["book_id"]
            if book_id in books:  # same edition cited by another course: fill gaps only
                for column in BOOK_COLUMNS:
                    books[book_id][column] = books[book_id][column] or book[column]
            else:
                books[book_id] = book
            used.update(n for n, _ in chosen)
            if item["cited_isbn13"] and method == "title":
                flag = "cited ISBN not found; matched by title"
                changes.add("book_id", "ISBN not found: title fallback", item["cited_isbn13"], book_id)
        else:
            method = "unresolved"
            flag = "needs review" if doubtful else "no match found"
        links.append({**item, "book_id": book_id, "match_method": method, "match_score": score,
                      "status": "resolved" if book_id else "flagged", "flag_reason": flag})

    interim = paths["interim"]
    write_csv(links, interim / "course_books.csv", LINK_COLUMNS)
    write_csv(list(books.values()), interim / "books.csv", BOOK_COLUMNS)
    write_csv(review, interim / "title_match_review.csv", REVIEW_COLUMNS)
    write_csv([r for n, r in enumerate(candidates) if n in used],
              interim / "api_records_used.csv", API_COLUMNS)
    write_csv([{**r, "reject_reason": "not_selected_by_matching"}
               for n, r in enumerate(candidates) if n not in used],
              paths["rejected"] / "api_records_rejected.csv", API_COLUMNS + ["reject_reason"])
    write_report(cfg, items, library, google, len(candidates), len(used), links, books)
    changes.save(cfg)
    log.info("integrate: %d items, %d books", len(links), len(books))


def write_report(cfg, items, library, google, total, used, links, books):
    methods = [x["match_method"] for x in links]
    keys = ["item_id", "query_type"]
    pairs = pd.merge(library[keys].drop_duplicates(), google[keys].drop_duplicates(),
                     on=keys, how="outer", indicator=True,
                     validate="one_to_one")["_merge"].value_counts()
    link_frame = pd.DataFrame(links, columns=LINK_COLUMNS)
    book_frame = pd.DataFrame(list(books.values()), columns=BOOK_COLUMNS)
    joined = link_frame.merge(book_frame[["book_id"]], on="book_id", how="left",
                              validate="many_to_one")
    stats = read_csv(cfg["paths"]["interim"] / "author_cache_stats.csv").iloc[0]
    lines = [
        "# Integration report", "",
        "## Merge 1: Open Library with Google Books",
        "- Keys: item_id + query_type. Cardinality: one-to-one on distinct keys (checked).",
        f"- Rows before: {len(library)} Open Library, {len(google)} Google Books.",
        f"- Keys matched: {pairs.get('both', 0)}; only Open Library: {pairs.get('left_only', 0)}; "
        f"only Google Books: {pairs.get('right_only', 0)}; keys after: {pairs.sum()}.", "",
        "## Merge 2: reading-list items with books",
        "- Matching keys: ISBN-13, then normalized title + author. Join key: book_id, "
        "many-to-one (checked).",
        f"- Item rows before: {len(items)}; after: {len(joined)}.",
        f"- Matched by ISBN: {methods.count('isbn')}; by title: {methods.count('title')}; "
        f"reading list only (unresolved): {methods.count('unresolved')}.",
        f"- API records used: {used}; catalogue only (not selected): {total - used}.", "",
        "## Author lookup cache",
        f"- References: {stats['author_references']}; unique authors: {stats['unique_authors']}; "
        f"requests saved: {stats['requests_saved']}.", ""]
    path = cfg["paths"]["reports"] / "integration_report.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    write_csv([["matched by ISBN", methods.count("isbn")],
               ["matched by title", methods.count("title")],
               ["reading list only", methods.count("unresolved")],
               ["catalogue records only", total - used]],
              cfg["paths"]["interim"] / "match_counts.csv", ["category", "rows"])
