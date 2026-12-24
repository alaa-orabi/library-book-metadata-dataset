"""End-to-end run on SYNTHETIC responses (test data only, never written to data/raw)."""
import json

import pytest
import requests

import pipeline
import utils
from http_cache import Fetcher

PAGE = """<html><head><title>Readings | Test Course | MIT</title></head><body><main>
<ul><li>Doe, Jane. <em>Synthetic Systems</em>. 2nd ed. Test Press, 2001. ISBN: 0306406152.</li>
<li>Roe, Richard. <em>Invented Methods</em>. Test Press, 2005.</li>
<li>Poe, Pat. <em>Nowhere Book</em>. Test Press, 2007.</li></ul></main></body></html>"""
ISBN = "9780306406157"


def fake_get(self, url, params=None, timeout=None):
    response = requests.Response()
    response.status_code, response.url = 200, url
    params = params or {}
    if url.endswith("robots.txt"):
        body = "User-agent: *\nAllow: /\n"
    elif "/courses/" in url:
        body = PAGE
    elif url.endswith(f"/isbn/{ISBN}.json"):
        body = {"key": "/books/OL1M", "title": "Synthetic Systems", "publish_date": "February 2001",
                "authors": [{"key": "/authors/OL1A"}], "languages": [{"key": "/languages/eng"}],
                "subjects": ["Testing"]}
    elif url.endswith("/authors/OL1A.json"):
        body = {"name": "Jane Doe"}
    elif url.endswith("/search.json"):
        docs = [{"key": "/works/OL2W", "title": "Invented Methods",
                 "author_name": ["Richard Roe"], "first_publish_year": 2005}]
        body = {"docs": docs if params["title"] == "Invented Methods" else []}
    elif "googleapis" in url:
        items = []
        if params["q"] == f"isbn:{ISBN}":
            items = [{"id": "g1", "volumeInfo": {
                "title": "Synthetic Systems", "authors": ["Jane Doe"],
                "publishedDate": "2001-02-03", "language": "en", "categories": ["Computers"],
                "industryIdentifiers": [{"type": "ISBN_13", "identifier": ISBN}]}}]
        body = {"totalItems": len(items), "items": items}
    else:
        response.status_code, body = 404, {}
    response._content = (body if isinstance(body, str) else json.dumps(body)).encode()
    return response


@pytest.fixture
def project(tmp_path, monkeypatch):
    real = utils.load_config()
    cfg = dict(real, contact_email="tester@example.org",
               courses=["https://ocw.mit.edu/courses/test-course/pages/readings/"])
    cfg["paths"] = {k: tmp_path / v.relative_to(utils.ROOT) for k, v in real["paths"].items()}
    cfg["validation"] = {"min_courses": 1, "max_courses": 15}
    cfg["paths"]["readme"].write_text(
        "<!-- counts:start -->\n<!-- counts:end -->\n<!-- figures:start -->\n<!-- figures:end -->\n",
        encoding="utf-8")
    monkeypatch.setattr(pipeline, "load_config", lambda: cfg)
    monkeypatch.setattr("time.sleep", lambda seconds: None)
    return cfg


def test_full_run_then_offline(project, monkeypatch):
    monkeypatch.setattr(requests.Session, "get", fake_get)
    pipeline.main([])
    final = project["paths"]["final"]
    books = utils.read_csv(final / "books.csv")
    links = utils.read_csv(final / "course_books.csv")
    assert list(links["match_method"]) == ["isbn", "title", "unresolved"]
    assert len(books) == 2
    first = books[books["isbn13"] == ISBN].iloc[0]
    assert first["pub_date_precision"] == "day" and first["edition"] == "2"
    assert len(list(project["paths"]["figures"].glob("*.png"))) == 6
    report = (project["paths"]["reports"] / "validation_report.md").read_text(encoding="utf-8")
    assert "FAIL" not in report
    assert "**2 books**" in project["paths"]["readme"].read_text(encoding="utf-8")

    def no_network(*args, **kwargs):
        raise AssertionError("network used in offline mode")

    monkeypatch.setattr(requests.Session, "get", no_network)
    before = (final / "books.csv").read_bytes()
    pipeline.main(["--offline"])
    pipeline.main(["--offline", "--stage", "integrate"])
    pipeline.main(["--offline", "--stage", "publish"])
    assert (final / "books.csv").read_bytes() == before


def test_retry_then_give_up(project, monkeypatch):
    calls = []

    def busy(self, url, params=None, timeout=None):
        calls.append(url)
        response = requests.Response()
        response.status_code = 429
        return response

    monkeypatch.setattr(requests.Session, "get", busy)
    fetcher = Fetcher(project)
    assert fetcher.get("openlibrary", "https://openlibrary.org/x.json") == (None, "")
    assert len(calls) == project["http"]["max_retries"] + 1
    assert not fetcher.manifest


def test_changed_raw_file_is_detected(project, monkeypatch):
    monkeypatch.setattr(requests.Session, "get", fake_get)
    fetcher = Fetcher(project)
    _, name = fetcher.get("openlibrary", "https://openlibrary.org/authors/OL1A.json")
    (project["paths"]["raw"] / name).write_text("edited", encoding="utf-8")
    with pytest.raises(RuntimeError):
        fetcher.verify()
