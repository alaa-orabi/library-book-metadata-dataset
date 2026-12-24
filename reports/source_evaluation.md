# Source evaluation (discovery stage)

| source | reliability | readability | cleanliness | longevity |
|---|---|---|---|---|
| MIT OpenCourseWare pages | High: published by MIT for real courses | Medium: HTML for people, layouts differ between courses | Low: free-text citations, mixed ISBN and author formats | Medium-high: long-running site, but page addresses have changed before |
| Open Library API | Medium: community-edited records | High: JSON, but several requests per book | Medium: missing fields, redirects, author references | Medium-high: run by the Internet Archive |
| Google Books API | Medium-high: large catalogue, some records incomplete | High: JSON with nested lists | Medium: partial dates, missing identifiers | Medium: commercial service, quotas and terms can change |

## Why each was chosen
- MIT OpenCourseWare supplies the reading lists, which define the question.
- Open Library gives openly available edition, work and author records.
- Google Books fills gaps (language, categories, availability) and cross-checks ISBNs.

This project has no downloadable bulk file: its project page lists one scraped source and two APIs.
