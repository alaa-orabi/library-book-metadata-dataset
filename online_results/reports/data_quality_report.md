# Data quality report

Missing-value policy: values are never guessed or imputed; unknown values stay empty.

## Parsed citations (before): 132 rows

| column | missing % |
|---|---|
| item_id | 0.0 |
| course_id | 0.0 |
| course_title | 0.0 |
| source_url | 0.0 |
| raw_file | 0.0 |
| raw_citation | 0.0 |
| cited_author | 0.8 |
| cited_title | 0.0 |
| cited_edition | 77.3 |
| cited_year | 3.0 |
| cited_isbn_raw | 32.6 |

## Books (after): 81 rows

| column | missing % |
|---|---|
| book_id | 0.0 |
| isbn13 | 1.2 |
| title | 0.0 |
| authors | 0.0 |
| edition | 66.7 |
| pub_date_utc | 0.0 |
| pub_date_precision | 0.0 |
| publication_year | 0.0 |
| language | 1.2 |
| categories | 4.9 |
| page_count | 2.5 |
| availability | 38.3 |
| sources | 0.0 |
| openlibrary_id | 4.9 |
| google_id | 38.3 |
| openlibrary_raw_file | 4.9 |
| google_raw_file | 38.3 |

## Duplicates and rejected citations

- article_not_a_book: 14
- duplicate_in_course: 10
- repeated book_id in books: 0
- items sharing a book with another item: 12

## Ranges

- publication_year: 1968 to 2021
- page_count: 10 to 1292
- edition: 1 to 7

## Plots

![Missing values](figures/missing_values.png)
![Publication year](figures/publication_year.png)
![Year before and after](figures/year_before_after.png)
