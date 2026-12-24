"""Downloads with a raw cache, manifest, retries, timeouts, delay and robots.txt."""
import csv
import hashlib
import time
from datetime import datetime, timezone
from urllib import robotparser
from urllib.parse import urlencode, urlsplit

import requests

from utils import log

MANIFEST_COLUMNS = ["file", "source_url", "retrieved_at_utc", "sha256", "rows", "notes"]
RETRY_STATUS = {429, 500, 502, 503, 504}


class Fetcher:
    def __init__(self, cfg, offline=False):
        self.cfg, self.offline = cfg, offline
        self.raw = cfg["paths"]["raw"]
        self.raw.mkdir(parents=True, exist_ok=True)
        self.manifest_path = self.raw / "MANIFEST.csv"
        self.manifest = {}
        if self.manifest_path.exists():
            with open(self.manifest_path, newline="", encoding="utf-8") as f:
                self.manifest = {r["source_url"]: r for r in csv.DictReader(f)}
        self.failures, self.last_request, self.robots = {}, 0.0, {}
        self.session = requests.Session()
        self.session.headers["User-Agent"] = (
            f"LibraryBookMetadataCourseProject/1.0 (contact: {cfg['contact_email']})")

    def verify(self):
        """Every raw file must still match the hash recorded in the manifest."""
        for row in self.manifest.values():
            self._read(row)
        log.info("raw files verified against manifest: %d", len(self.manifest))

    def _read(self, row):
        data = (self.raw / row["file"]).read_bytes()
        if hashlib.sha256(data).hexdigest() != row["sha256"]:
            raise RuntimeError(f"Raw file changed since download: {row['file']}")
        return data

    def get(self, source, url, params=None, ext="json", count_rows=None, secret=None):
        """Return (content_bytes, raw_file). content is None if unavailable or not found.
        `secret` parameters (API key) are sent but never written to the manifest."""
        full_url = url + ("?" + urlencode(params) if params else "")
        row = self.manifest.get(full_url)
        if row:
            data = self._read(row)
            found = not row["notes"].startswith("status=404")
            return (data if found else None), row["file"]
        if self.offline:
            log.warning("offline: not in cache: %s", full_url)
            return None, ""
        response = self._request(url, {**(params or {}), **(secret or {})}, full_url)
        if response is None:
            return None, ""
        return self._save(source, full_url, response, ext, count_rows)

    def _request(self, url, params, shown_url):
        email = self.cfg["contact_email"]
        if "CHANGE_ME" in email or "@" not in email:
            raise SystemExit("Set contact_email in config.yaml before downloading.")
        http, host = self.cfg["http"], urlsplit(url).netloc
        if self.failures.get(host, 0) >= http["max_consecutive_failures"]:
            log.error("skipped (too many failures for %s): %s", host, shown_url)
            return None
        problem = ""
        for attempt in range(http["max_retries"] + 1):
            delay = max(1.0, http["delay_seconds"])
            time.sleep(max(0.0, delay - (time.monotonic() - self.last_request)))
            wait = http["backoff_seconds"] * 2 ** attempt
            try:
                self.last_request = time.monotonic()
                response = self.session.get(url, params=params or None,
                                            timeout=http["timeout_seconds"])
                if response.status_code in (200, 404):
                    self.failures[host] = 0
                    return response
                problem = f"HTTP {response.status_code}"
                if response.status_code not in RETRY_STATUS:
                    break
                retry_after = response.headers.get("Retry-After", "")
                if retry_after.isdigit():
                    wait = min(max(wait, int(retry_after)), 120)
            except requests.RequestException as error:
                problem = type(error).__name__  # the message may contain the API key
            if attempt < http["max_retries"]:
                log.warning("%s, retry in %ss: %s", problem, wait, shown_url)
                time.sleep(wait)
        self.failures[host] = self.failures.get(host, 0) + 1
        log.error("request failed (%s): %s", problem, shown_url)
        return None

    def _save(self, source, full_url, response, ext, count_rows):
        now = datetime.now(timezone.utc)
        digest = hashlib.sha1(full_url.encode()).hexdigest()[:16]
        name = f"{source}/{now:%Y-%m-%d}_{digest}.{ext}"
        path = self.raw / name
        path.parent.mkdir(parents=True, exist_ok=True)
        data = response.content
        path.write_bytes(data)
        rows = 0
        if response.status_code == 200:
            rows = 1
            if count_rows:
                try:
                    rows = count_rows(data)
                except ValueError:
                    log.error("unreadable response: %s", full_url)
        notes = f"status={response.status_code}"
        if response.history:
            notes += f"; redirected_to={response.url.split('?')[0]}"
        self.manifest[full_url] = dict(zip(MANIFEST_COLUMNS, [
            name, full_url, now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            hashlib.sha256(data).hexdigest(), rows, notes]))
        with open(self.manifest_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, MANIFEST_COLUMNS)
            writer.writeheader()
            writer.writerows(self.manifest.values())
        return (data if response.status_code == 200 else None), name

    def allowed(self, url):
        """robots.txt check (the robots file is cached like any other page)."""
        parts = urlsplit(url)
        if parts.netloc not in self.robots:
            robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
            data, _ = self.get("ocw", robots_url, ext="txt")
            if data is None and robots_url not in self.manifest:
                return False  # robots.txt could not be read: do not scrape
            parser = robotparser.RobotFileParser()
            parser.parse((data or b"").decode("utf-8", "replace").splitlines())
            self.robots[parts.netloc] = parser
        return self.robots[parts.netloc].can_fetch(self.session.headers["User-Agent"], url)
