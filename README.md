# Library Book Metadata Dataset (Project14)

## 1. Question
What editions, subjects, languages and availability do the books on MIT OpenCourseWare course reading lists have,
and which list items cannot be identified??

## 2. Sources
Details: [reports/source_evaluation.md](reports/source_evaluation.md).

| source | contains | main defects | 
|---|---|---|
| MIT OpenCourseWare readings/syllabus pages (scraped) | free-text book citations | ISBN-10/13 with or without hyphens, edition text inside titles, author names in different orders |
| Open Library API | editions, works, authors, subjects | redirects, authors stored as references, missing pages |
| Google Books API | volumes by ISBN or title | identifiers and categories as lists, dates as year, month or day; request quotas |

## 3. How to run
Python 3.11 or newer.

```
pip install -r requirements.txt
```
1. Put your email in `contact_email` in `config.yaml` (sent in the User-Agent).
2. API keys: Open Library needs none. A Google Books key is optional but recommended, because requests without
   one are often refused. Set it in the environment variable `GOOGLE_BOOKS_API_KEY` (never in a file).
3. Run everything with one command:

```
python src/pipeline.py
```

| command | use |
|---|---|
| `python src/pipeline.py --offline` | rebuild from saved raw data, no downloads (defense) |
| `python src/pipeline.py --offline --stage integrate` | re-run one stage, e.g. after changing a threshold |
| `python src/pipeline.py --download-sample 10` | show the download step on 10 items (saved in `data/sample/`) |
| `python -m pytest` | run the tests |

Stages in order: scrape, clean, lookup, integrate, transform, validate, publish. After changing one stage, re-run it
and every later stage.

**Reviewing fuzzy matches.** Open `data/interim/title_match_review.csv`. For each pair you judge, add a line
`item_id,candidate_id,accept` (or `reject`) to `data/review_decisions.csv`, then re-run from `integrate`.

Outputs: `data/final/` (dataset, course-book link table, unresolved titles, data dictionary) and `reports/`.

## 4. Row counts
Written by the pipeline. Rows reconcile as raw = rejected + final for each source.

<!-- counts:start -->
| source | raw rows | rejected | final rows (used) |
|---|---|---|---|
| MIT OCW citations | 132 | 24 | 108 |
| Open Library records | 109 | 22 | 87 |
| Google Books records | 232 | 176 | 56 |

Final dataset: **81 books**, 17 columns (books.csv); **108 course-book links**, 17 columns.
<!-- counts:end -->

## 5. Key cleaning decisions
1. Missing values are never imputed, because a guessed year or language would look like a catalogue fact.
2. ISBNs are cleaned, check digits verified and ISBN-10 converted to ISBN-13; an invalid ISBN is left empty and
   logged, and the item falls back to title matching.
3. One row per edition (ISBN-13): two editions are two rows, because pages, year and availability differ.
4. A title match is accepted automatically only at similarity 0.90 or more, with a shared author last name and no
   edition conflict. Scores from 0.75 that are not accepted go to the review file.
5. A title-only Open Library result describes a work, so it gets no ISBN; its year is the first publication year.
6. Duplicate citations within one course are rejected; the same book in two courses keeps two link rows and one
   book row.
7. Partial dates are stored as UTC with unknown month/day set to 01 and a `pub_date_precision` column; the
   histogram uses the year only, so every precision falls in its year.
8. Quoted article citations with journal markers (vol., no., pp., Journal, Proceedings) and no ISBN are rejected as non-books; some magazine articles lack these markers and remain as unresolved items. Every rejected row is saved with a reason.

## 6. Figures
<!-- figures:start -->
![publication_year.png](reports/figures/publication_year.png)

The median publication year is 1998 (81 dated books, 0 without a date).

![books_by_language.png](reports/figures/books_by_language.png)

The most frequent language code is 'en' with 80 of 81 books.

![top_subjects.png](reports/figures/top_subjects.png)

The most frequent subject is 'computers' with 33 of 81 books.

![missing_values.png](reports/figures/missing_values.png)

The largest improvement is in 'language': 84.3 percentage points less missing.

![year_before_after.png](reports/figures/year_before_after.png)

Median year: 1997 in citations, 1998 in the cleaned books.

![match_results.png](reports/figures/match_results.png)

93 of 108 reading-list items were matched; 15 stayed unresolved and 198 API records were not used.

<!-- figures:end -->

## 7. Limitations
- Reading lists cover only the configured courses, many of them old; they do not describe current teaching.
- Citation splitting uses pattern rules and can be wrong on unusual formats. Compare with `raw_citation`.
- Citations with neither an ISBN nor an italic title (plain text) are not detected.
- Availability is what Google Books or Open Library report online, not what a university library holds.
- Subjects and categories come from two vocabularies and are not merged into one.
- Results depend on what the APIs returned on the retrieval date.
- A title-only match can point to a different edition (match_method = title).

## 8. Team roles

| member | role | files |
|---|---|---|
| Amr Tarek | Scraping | `src/discovery.py`, `src/http_cache.py` (page cache, snapshots, manifest) |
| Afnan Magdy | Profiling and cleaning | `src/cleaning.py`, `src/isbn.py`, `data/review_decisions.csv`, quality report in `src/publishing.py`, `reports/source_evaluation.md` |
| Alaa orabi| API ingestion and provenance | `src/ingestion.py` |
| Sama Taha | Dates, transformation and text | `src/dates.py`, `src/transformation.py`, `src/text.py` |
| Loay Magdy | Integration and validation | `src/integration.py`, `src/validation.py` |
| Jana Abdelkarim | Visualization and publishing | figures and final outputs in `src/publishing.py`, `src/pipeline.py`, `src/utils.py`, `config.yaml`, `schedule.md`, `README.md` |
                
