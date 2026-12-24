# Integration report

## Merge 1: Open Library with Google Books
- Keys: item_id + query_type. Cardinality: one-to-one on distinct keys (checked).
- Rows before: 109 Open Library, 232 Google Books.
- Keys matched: 53; only Open Library: 37; only Google Books: 17; keys after: 107.

## Merge 2: reading-list items with books
- Matching keys: ISBN-13, then normalized title + author. Join key: book_id, many-to-one (checked).
- Item rows before: 108; after: 108.
- Matched by ISBN: 83; by title: 10; reading list only (unresolved): 15.
- API records used: 143; catalogue only (not selected): 198.

## Author lookup cache
- References: 100; unique authors: 80; requests saved: 20.
