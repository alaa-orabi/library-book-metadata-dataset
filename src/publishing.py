"""Stage 'publish': final dataset, data dictionary, reports, 6 figures, README numbers."""
import re
import shutil

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from utils import CHANGE_COLUMNS, log, read_csv, write_csv

FINAL_FILES = ["books.csv", "course_books.csv", "book_authors.csv", "book_categories.csv",
               "unresolved_titles.csv"]
INTEGERS = {"edition", "cited_edition", "cited_year", "page_count", "publication_year",
            "author_order", "category_order"}
DESCRIPTIONS = {
    "item_id": "Reading-list item: course id # position of the citation on the page",
    "course_id": "MIT OCW course slug", "course_title": "Course page title",
    "source_url": "Scraped page", "raw_file": "Raw snapshot in data/raw",
    "raw_citation": "Citation text as found on the page",
    "cited_author": "Author(s) split from the citation, ' | ' separated",
    "cited_title": "Title split from the citation", "cited_edition": "Edition number cited",
    "cited_year": "Year written in the citation", "cited_isbn_raw": "ISBN as written",
    "cited_isbn13": "Verified ISBN-13 from the citation",
    "book_id": "ISBN-13, or NOISBN-<hash> when none is known",
    "match_method": "isbn, title or unresolved",
    "match_score": "Title similarity 0-1 (title matches)", "status": "resolved or flagged",
    "flag_reason": "Why the item needs attention", "isbn13": "Verified ISBN-13 of the edition",
    "title": "Book title", "authors": "Authors, ' | ' separated", "edition": "Edition number",
    "pub_date_utc": "Publication date at 00:00 UTC; unknown month/day set to 01",
    "pub_date_precision": "year, month or day: which parts of pub_date_utc are real",
    "publication_year": "Publication year", "language": "Language code (ISO 639)",
    "categories": "Subjects/categories, ' | ' separated", "page_count": "Number of pages",
    "availability": "Google Books viewability and saleability, or Open Library ebook access",
    "sources": "APIs that supplied the record", "openlibrary_id": "Open Library key",
    "google_id": "Google Books volume id", "openlibrary_raw_file": "Raw Open Library file",
    "google_raw_file": "Raw Google Books file", "author_order": "Position of the author",
    "author": "One author", "category_order": "Position of the category",
    "category": "One category"}


def save_figure(cfg, name, title, xlabel, ylabel, axis):
    axis.set_title(title)
    axis.set_xlabel(xlabel)
    axis.set_ylabel(ylabel)
    axis.figure.tight_layout()
    axis.figure.savefig(cfg["paths"]["figures"] / name, dpi=150)
    plt.close(axis.figure)


def bar(series, axis):
    """Sorted horizontal bars, largest on top."""
    if len(series):
        series.sort_values().plot.barh(ax=axis)
    else:
        axis.text(0.5, 0.5, "no data", ha="center", transform=axis.transAxes)


def make_figures(cfg, books, links, raw, categories):
    """Draw the 6 figures; return [(file, finding)]."""
    cfg["paths"]["figures"].mkdir(parents=True, exist_ok=True)
    notes = []
    years = pd.to_numeric(books["publication_year"], errors="coerce").dropna().astype(int)
    axis = plt.subplots(figsize=(8, 5))[1]
    if len(years):
        years.plot.hist(ax=axis, bins=range(years.min(), years.max() + 2))
    save_figure(cfg, "publication_year.png", "Publication year of reading-list books",
                "Publication year", "Books (count)", axis)
    notes.append(("publication_year.png",
                  f"The median publication year is {years.median():.0f} ({len(years)} dated books, "
                  f"{len(books) - len(years)} without a date)." if len(years)
                  else "No book has a publication date."))

    for file, series, title, ylabel in (
            ("books_by_language.png", books["language"].replace("", "unknown").value_counts(),
             "Books by language", "Language code"),
            ("top_subjects.png", categories["category"].str.lower().value_counts().head(15),
             "Top 15 subjects", "Subject")):
        axis = plt.subplots(figsize=(9, 6))[1]
        bar(series, axis)
        save_figure(cfg, file, title, "Books (count)", ylabel, axis)
        notes.append((file, f"The most frequent {ylabel.lower()} is '{series.index[0]}' with "
                            f"{series.iloc[0]} of {len(books)} books." if len(series)
                      else "No data for this figure."))

    joined = links[["book_id"]].merge(books, on="book_id", how="left",
                                      validate="many_to_one").fillna("")
    pairs = {"author": ("cited_author", "authors"), "title": ("cited_title", "title"),
             "edition": ("cited_edition", "edition"), "year": ("cited_year", "publication_year"),
             "isbn": ("cited_isbn_raw", "isbn13"), "language": (None, "language"),
             "categories": (None, "categories")}
    missing = pd.DataFrame({
        "before (parsed citation)": {k: (raw[b] == "").mean() * 100 if b else 100.0
                                     for k, (b, _) in pairs.items()},
        "after (cleaned and enriched)": {k: (joined[a] == "").mean() * 100
                                         for k, (_, a) in pairs.items()}})
    missing = missing.sort_values("before (parsed citation)")
    axis = plt.subplots(figsize=(9, 6))[1]
    missing.plot.barh(ax=axis)
    save_figure(cfg, "missing_values.png", "Missing values before and after cleaning",
                "Missing (% of rows)", "Column", axis)
    change = missing.iloc[:, 0] - missing.iloc[:, 1]
    notes.append(("missing_values.png",
                  f"The largest improvement is in '{change.idxmax()}': "
                  f"{change.max():.1f} percentage points less missing."))

    compare = pd.DataFrame({
        "before (citation year)":
            pd.to_numeric(raw["cited_year"], errors="coerce").reset_index(drop=True),
        "after (book year)": years.reset_index(drop=True)})
    has_both = bool(compare.notna().any().all())
    axis = plt.subplots(figsize=(8, 5))[1]
    if has_both:
        compare.plot.box(ax=axis)
    save_figure(cfg, "year_before_after.png", "Publication year before and after cleaning",
                "Dataset stage", "Year", axis)
    notes.append(("year_before_after.png",
                  f"Median year: {compare.iloc[:, 0].median():.0f} in citations, "
                  f"{compare.iloc[:, 1].median():.0f} in the cleaned books." if has_both
                  else "Not enough year data to compare."))

    counts = read_csv(cfg["paths"]["interim"] / "match_counts.csv")
    series = counts.set_index("category")["rows"].astype(int)
    axis = plt.subplots(figsize=(9, 5))[1]
    bar(series, axis)
    save_figure(cfg, "match_results.png", "Main merge: matched and one-sided rows",
                "Rows (count)", "Result", axis)
    matched = series["matched by ISBN"] + series["matched by title"]
    notes.append(("match_results.png",
                  f"{matched} of {len(links)} reading-list items were matched; "
                  f"{series['reading list only']} stayed unresolved and "
                  f"{series['catalogue records only']} API records were not used."))
    return notes


def quality_report(books, links, raw, rejected):
    lines = ["# Data quality report", "",
             "Missing-value policy: values are never guessed or imputed; unknown values stay "
             "empty.", ""]
    for name, frame in (("Parsed citations (before)", raw), ("Books (after)", books)):
        lines += [f"## {name}: {len(frame)} rows", "", "| column | missing % |", "|---|---|"]
        lines += [f"| {c} | {(frame[c] == '').mean() * 100:.1f} |" for c in frame.columns]
        lines.append("")
    lines += ["## Duplicates and rejected citations", ""]
    reasons = rejected["reject_reason"].value_counts()
    lines += [f"- {reason}: {count}" for reason, count in reasons.items()] or ["- none rejected"]
    shared = int(links.loc[links["book_id"] != "", "book_id"].duplicated().sum())
    lines += [f"- repeated book_id in books: {int(books['book_id'].duplicated().sum())}",
              f"- items sharing a book with another item: {shared}", "", "## Ranges", ""]
    for column in ("publication_year", "page_count", "edition"):
        values = pd.to_numeric(books[column], errors="coerce").dropna()
        text = f"{values.min():.0f} to {values.max():.0f}" if len(values) else "no data"
        lines.append(f"- {column}: {text}")
    lines += ["", "## Plots", "", "![Missing values](figures/missing_values.png)",
              "![Publication year](figures/publication_year.png)",
              "![Year before and after](figures/year_before_after.png)", ""]
    return "\n".join(lines)


def replace_block(text, name, body):
    return re.sub(f"(<!-- {name}:start -->).*?(<!-- {name}:end -->)",
                  lambda m: f"{m.group(1)}\n{body}\n{m.group(2)}", text, flags=re.S)


def update_readme(cfg, links, books, raw, rejected, notes):
    used = read_csv(cfg["paths"]["interim"] / "api_records_used.csv")
    dropped = read_csv(cfg["paths"]["rejected"] / "api_records_rejected.csv")
    table = ["| source | raw rows | rejected | final rows (used) |", "|---|---|---|---|",
             f"| MIT OCW citations | {len(raw)} | {len(rejected)} | {len(links)} |"]
    for label, key in (("Open Library records", "openlibrary"),
                       ("Google Books records", "google_books")):
        kept, out = int((used["source"] == key).sum()), int((dropped["source"] == key).sum())
        table.append(f"| {label} | {kept + out} | {out} | {kept} |")
    table += ["", f"Final dataset: **{len(books)} books**, {len(books.columns)} columns "
                  f"(books.csv); **{len(links)} course-book links**, "
                  f"{len(links.columns)} columns."]
    figures = [f"![{f}](reports/figures/{f})\n\n{finding}\n" for f, finding in notes]
    path = cfg["paths"]["readme"]
    text = path.read_text(encoding="utf-8")
    text = replace_block(text, "counts", "\n".join(table))
    text = replace_block(text, "figures", "\n".join(figures))
    path.write_text(text, encoding="utf-8")


def run(cfg):
    paths = cfg["paths"]
    interim, final, reports = paths["interim"], paths["final"], paths["reports"]
    final.mkdir(parents=True, exist_ok=True)
    reports.mkdir(parents=True, exist_ok=True)
    dictionary = []
    for name in FINAL_FILES:
        shutil.copyfile(interim / name, final / name)
        for column in read_csv(final / name).columns:
            kind = ("integer" if column in INTEGERS else "datetime (UTC)"
                    if column == "pub_date_utc"
                    else "number" if column == "match_score" else "text")
            dictionary.append([name, column, kind, DESCRIPTIONS[column]])
    write_csv(dictionary, final / "data_dictionary.csv",
              ["table", "column", "type", "description"])

    changes = [read_csv(p) for p in sorted(interim.glob("changes_*.csv"))]
    changelog = pd.concat(changes) if changes else pd.DataFrame(columns=CHANGE_COLUMNS)
    write_csv(changelog, reports / "cleaning_changelog.csv", CHANGE_COLUMNS)

    books = read_csv(final / "books.csv")
    links = read_csv(final / "course_books.csv")
    categories = read_csv(final / "book_categories.csv")
    raw = read_csv(interim / "ocw_citations.csv")
    rejected = read_csv(paths["rejected"] / "citations_rejected.csv")
    notes = make_figures(cfg, books, links, raw, categories)
    (reports / "visualization_notes.md").write_text(
        "# Visualization notes\n\n" + "".join(
            f"## {f}\n![{f}](figures/{f})\n\n{n}\n\n" for f, n in notes), encoding="utf-8")
    (reports / "data_quality_report.md").write_text(
        quality_report(books, links, raw, rejected), encoding="utf-8")
    update_readme(cfg, links, books, raw, rejected, notes)
    log.info("publish: %d books, %d links, %d figures", len(books), len(links), len(notes))
