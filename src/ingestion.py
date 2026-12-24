"""Stage 'lookup': Open Library and Google Books, by ISBN and by title."""
import json
import os

from dates import parse_partial_date
from isbn import to_isbn13
from text import extract_edition, squash
from utils import SEP, ChangeLog, log, read_csv, write_csv

COLUMNS = ["item_id", "query_type", "source", "candidate_id", "isbn13", "title", "authors",
           "edition", "pub_date_raw", "pub_date_utc", "pub_date_precision", "publication_year",
           "languages", "categories", "page_count", "availability", "raw_file"]
LANGUAGES = {"eng": "en", "fre": "fr", "ger": "de", "spa": "es", "ara": "ar", "chi": "zh",
             "jpn": "ja", "rus": "ru", "ita": "it", "por": "pt"}


def parse_json(data):
    try:
        return json.loads(data) if data else None
    except ValueError:
        log.error("invalid JSON in API response")
        return None


class OpenLibrary:
    def __init__(self, cfg, fetcher):
        self.cfg, self.fetcher = cfg["api"], fetcher
        self.author_cache, self.author_references = {}, 0

    def json(self, path, params=None, count_rows=None):
        data, raw_file = self.fetcher.get("openlibrary", self.cfg["openlibrary"] + path, params,
                                          count_rows=count_rows)
        return parse_json(data), raw_file

    def author(self, key):
        """Second request for an author reference; each author is asked only once."""
        self.author_references += 1
        if key not in self.author_cache:
            record, _ = self.json(f"{key}.json")
            if record and record.get("type", {}).get("key") == "/type/redirect":
                record, _ = self.json(f"{record['location']}.json")
            self.author_cache[key] = (record or {}).get("name", "")
        return self.author_cache[key]

    def by_isbn(self, isbn):
        edition, raw_file = self.json(f"/isbn/{isbn}.json")
        if not edition:
            return []
        work = {}
        if edition.get("works"):
            work = self.json(f"{edition['works'][0]['key']}.json")[0] or {}
        keys = [a["key"] for a in edition.get("authors", []) if "key" in a]
        keys = keys or [a["author"]["key"] for a in work.get("authors", []) if "author" in a]
        title = edition.get("title", "")
        if edition.get("subtitle"):
            title += ": " + edition["subtitle"]
        return [{
            "source": "openlibrary", "candidate_id": edition.get("key", ""), "isbn13": isbn,
            "title": title, "authors": [n for n in map(self.author, keys) if n],
            "edition_text": f"{title} {edition.get('edition_name', '')}",
            "pub_date_raw": edition.get("publish_date", ""),
            "languages": [x["key"].split("/")[-1] for x in edition.get("languages", [])],
            "categories": edition.get("subjects") or work.get("subjects", []),
            "page_count": edition.get("number_of_pages", ""), "availability": "",
            "raw_file": raw_file}]

    def by_title(self, title, author):
        params = {"title": title, "limit": self.cfg["openlibrary_search_limit"],
                  "fields": "key,title,subtitle,author_name,first_publish_year,language,"
                            "subject,ebook_access"}
        if author:
            params["author"] = author
        result, raw_file = self.json("/search.json", params,
                                     count_rows=lambda d: len(json.loads(d).get("docs", [])))
        records = []
        for doc in (result or {}).get("docs", []):
            full = doc.get("title", "") + (f": {doc['subtitle']}" if doc.get("subtitle") else "")
            # A search result is a work, not one edition: no ISBN is assigned.
            records.append({
                "source": "openlibrary", "candidate_id": doc.get("key", ""), "isbn13": "",
                "title": full, "authors": doc.get("author_name", []), "edition_text": full,
                "pub_date_raw": str(doc.get("first_publish_year", "")),
                "languages": doc.get("language", []), "categories": doc.get("subject", []),
                "page_count": "", "availability": doc.get("ebook_access", ""),
                "raw_file": raw_file})
        return records


def google_record(volume, raw_file, wanted_isbn=""):
    info = volume.get("volumeInfo", {})
    found = [to_isbn13(i.get("identifier", "")) for i in info.get("industryIdentifiers", [])
             if i.get("type", "").startswith("ISBN")]
    found = [i for i in found if i]
    title = info.get("title", "") + (f": {info['subtitle']}" if info.get("subtitle") else "")
    availability = [volume.get("accessInfo", {}).get("viewability", ""),
                    volume.get("saleInfo", {}).get("saleability", "")]
    return {
        "source": "google_books", "candidate_id": volume.get("id", ""),
        "isbn13": wanted_isbn if wanted_isbn in found else (found[0] if found else ""),
        "found_isbns": found, "title": title, "authors": info.get("authors", []),
        "edition_text": title, "pub_date_raw": info.get("publishedDate", ""),
        "languages": [info["language"]] if info.get("language") else [],
        "categories": info.get("categories", []), "page_count": info.get("pageCount", "") or "",
        "availability": "; ".join(a for a in availability if a), "raw_file": raw_file}


def google_search(cfg, fetcher, query, max_pages):
    """Paginate with startIndex until a short page, the total, or max_pages."""
    api, records = cfg["api"], []
    key = os.environ.get(api["google_key_env"])
    for page in range(max_pages):
        start = page * api["google_page_size"]
        data, raw_file = fetcher.get(
            "google_books", api["google_books"],
            {"q": query, "startIndex": start, "maxResults": api["google_page_size"]},
            count_rows=lambda d: len(json.loads(d).get("items", [])),
            secret={"key": key} if key else None)
        result = parse_json(data) or {}
        items = result.get("items", [])
        records += [(volume, raw_file) for volume in items]
        if len(items) < api["google_page_size"] or start + len(items) >= result.get("totalItems", 0):
            break
    return records


def to_row(item_id, record, changes):
    """Standardize one API record: dates, languages, lists."""
    raw_date = squash(record["pub_date_raw"])
    stamp, precision, year = parse_partial_date(raw_date)
    if raw_date and not stamp:
        log.warning("invalid publication date '%s' (%s)", raw_date, record["candidate_id"])
        changes.add("pub_date_utc", "unrecognized date format: left empty", raw_date, "")
    elif raw_date:
        changes.add("pub_date_utc", "partial date to UTC with precision", raw_date,
                    f"{stamp} ({precision})")
    languages = []
    for code in record["languages"]:
        new = LANGUAGES.get(code, code.split("-")[0].lower())
        if new != code:
            changes.add("languages", "language code standardized", code, new)
        languages.append(new)
    categories = [squash(c) for c in record["categories"] if squash(c)]
    return {
        "item_id": item_id, "query_type": record["query_type"], "source": record["source"],
        "candidate_id": record["candidate_id"], "isbn13": record["isbn13"],
        "title": squash(record["title"]), "authors": SEP.join(map(squash, record["authors"])),
        "edition": extract_edition(record["edition_text"]), "pub_date_raw": raw_date,
        "pub_date_utc": stamp, "pub_date_precision": precision, "publication_year": year,
        "languages": SEP.join(dict.fromkeys(languages)),
        "categories": SEP.join(dict.fromkeys(categories)),
        "page_count": str(record["page_count"]), "availability": record["availability"],
        "raw_file": record["raw_file"]}


def run(cfg, fetcher, limit=None):
    items = read_csv(cfg["paths"]["interim"] / "ocw_items.csv").to_dict("records")[:limit]
    library, changes, rows = OpenLibrary(cfg, fetcher), ChangeLog("clean_api"), []
    for item in items:
        isbn, records, by_title = item["cited_isbn13"], [], True
        if isbn:
            records = library.by_isbn(isbn)
            matches = [google_record(v, f, isbn) for v, f in
                       google_search(cfg, fetcher, f"isbn:{isbn}", 1)]
            records += [r for r in matches if isbn in r["found_isbns"]][:1]
            for record in records:
                record["query_type"] = "isbn"
            by_title = not records  # title fallback only if the ISBN found nothing
        if by_title and item["cited_title"]:
            title = item["cited_title"].replace('"', "")
            author = item["cited_author"].split(SEP)[0]
            query = f'intitle:"{title}"'
            if author:
                query += f' inauthor:"{author.split()[-1]}"'
            found = library.by_title(title, author)
            found += [google_record(v, f) for v, f in
                      google_search(cfg, fetcher, query, cfg["api"]["google_max_pages"])]
            for record in found:
                record["query_type"] = "title"
            records += found
        rows += [to_row(item["item_id"], record, changes) for record in records]
    for source, name in (("openlibrary", "openlibrary_books.csv"),
                         ("google_books", "google_books.csv")):
        part = [r for r in rows if r["source"] == source]
        write_csv(part, cfg["paths"]["interim"] / name, COLUMNS)
        log.info("lookup: %d %s records", len(part), source)
    references, unique = library.author_references, len(library.author_cache)
    write_csv([[references, unique, references - unique]],
              cfg["paths"]["interim"] / "author_cache_stats.csv",
              ["author_references", "unique_authors", "requests_saved"])
    changes.save(cfg)
