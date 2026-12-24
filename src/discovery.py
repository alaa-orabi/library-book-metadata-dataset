"""Stage 'scrape': collect reading lists from MIT OCW and split each citation."""
from bs4 import BeautifulSoup

from text import ISBN, YEAR, parse_citation, squash
from utils import SEP, log, write_csv

COLUMNS = ["item_id", "course_id", "course_title", "source_url", "raw_file", "raw_citation",
           "cited_author", "cited_title", "cited_edition", "cited_year", "cited_isbn_raw"]
MARK = "\u00a7\u00a7"


def citation_blocks(html):
    """Yield (text, italic_title) for every paragraph, list item or table cell."""
    soup = BeautifulSoup(html, "lxml")
    main = (soup.select_one("main#course-content-section") or soup.find("main")
            or soup.find("article") or soup.body)
    if main is None:
        return
    for tag in main(["script", "style", "nav", "header", "footer", "img"]):
        tag.decompose()
    for br in main.find_all("br"):
        br.replace_with(MARK)
    for block in main.find_all(["p", "li", "td"]):
        if block.find(["p", "li", "td"]):
            continue
        italics = [squash(t.get_text()) for t in block.find_all(["em", "i"])]
        for part in block.get_text().split(MARK):
            part = squash(part)
            if part:
                yield part, next((t for t in italics if len(t) > 3 and t in part), "")


def is_citation(text, italic_title):
    """A book citation has an ISBN, or an italic title plus a year and 'Last, First' author."""
    if ISBN.search(text):
        return True
    words = text.split(",")[0].split()
    return bool(italic_title and YEAR.search(text) and "," in text and 0 < len(words) <= 3)


def course_info(url, html):
    course_id = url.split("/courses/")[1].split("/")[0]
    soup = BeautifulSoup(html, "lxml")
    title = soup.title.get_text() if soup.title else course_id
    parts = [squash(p) for p in title.split("|")]
    return course_id, parts[1] if len(parts) > 2 else parts[0]


def run(cfg, fetcher, limit=None):
    rows = []
    for url in cfg["courses"]:
        if limit and len(rows) >= limit:
            break
        if not fetcher.allowed(url):
            log.error("not scraped (robots.txt disallows it or could not be read): %s", url)
            continue
        data, raw_file = fetcher.get(
            "ocw", url, ext="html", count_rows=lambda d: sum(1 for _ in citation_blocks(d)))
        if data is None:
            log.error("course page not available: %s", url)
            continue
        course_id, course_title = course_info(url, data)
        found = 0
        for text, italic in citation_blocks(data):
            if not is_citation(text, italic):
                continue
            found += 1
            parsed = parse_citation(text, italic)
            rows.append([f"{course_id}#{found:03d}", course_id, course_title, url, raw_file,
                         text, SEP.join(parsed["author"]), parsed["title"], parsed["edition"],
                         parsed["year"], parsed["isbn_raw"]])
        if found:
            log.info("%s: %d citations", course_id, found)
        else:
            log.warning("%s: no citations found", course_id)
    if not rows:
        raise SystemExit("No citations collected. Check internet access, config.yaml and the log.")
    write_csv(rows[:limit], cfg["paths"]["interim"] / "ocw_citations.csv", COLUMNS)
    log.info("scrape: %d citations", len(rows[:limit]))
