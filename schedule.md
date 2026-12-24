# Schedule and retry plan

Reading lists change rarely, so run once a month (day 1, 03:00).

Windows Task Scheduler (replace the path):
```
schtasks /Create /SC MONTHLY /D 1 /ST 03:00 /TN LibraryBooks /TR "cmd /c cd /d C:\path\to\project && python src\pipeline.py"
```
cron:
```
0 3 1 * * cd /path/to/project && python src/pipeline.py
```

Saved pages and API answers are reused, so a scheduled run downloads only what is missing. To take a new snapshot,
copy the project to a new folder and empty `data/raw/` there; never edit or overwrite existing raw files.

## Retry plan
- Timeouts, connection errors, HTTP 429 and 5xx: up to 4 retries, waiting 2, 4, 8, 16 seconds (longer if the
  server sends `Retry-After`, at most 120).
- After 5 failed requests in a row to one host, that host is skipped for the rest of the run.
- Failed answers are not cached, so the next run tries them again. Check `logs/pipeline.log` for `ERROR`.
