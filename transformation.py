"""Stage 'transform': one row per book author and per book category; unresolved list."""
from utils import SEP, log, read_csv, write_csv


def explode(books, column, name):
    rows = []
    for book in books.to_dict("records"):
        values = [v for v in book[column].split(SEP) if v]
        rows += [[book["book_id"], order, value] for order, value in enumerate(values, 1)]
    return rows, ["book_id", f"{name}_order", name]


def run(cfg):
    interim = cfg["paths"]["interim"]
    books = read_csv(interim / "books.csv")
    links = read_csv(interim / "course_books.csv")
    for column, name, file in (("authors", "author", "book_authors.csv"),
                               ("categories", "category", "book_categories.csv")):
        rows, columns = explode(books, column, name)
        write_csv(rows, interim / file, columns)
        log.info("transform: %s %d rows", file, len(rows))
    write_csv(links[links["status"] != "resolved"], interim / "unresolved_titles.csv",
              list(links.columns))
