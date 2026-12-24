from pathlib import Path

import pandas as pd
import streamlit as st


# ---------------------------------------------------------
# Library Metadata Explorer
# Reads the published CSV files without changing the pipeline.
# ---------------------------------------------------------

st.set_page_config(
    page_title="Library Metadata Explorer",
    page_icon="📚",
    layout="wide",
    initial_sidebar_state="expanded",
)

BASE_DIR = Path(__file__).resolve().parent
FINAL_DIR = BASE_DIR / "data" / "final"


@st.cache_data
def load_csv(filename):
    path = FINAL_DIR / filename
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path, keep_default_na=False)


books = load_csv("books.csv")
authors = load_csv("book_authors.csv")
categories = load_csv("book_categories.csv")
course_books = load_csv("course_books.csv")
unresolved = load_csv("unresolved_titles.csv")

# Normalize book_id across all datasets before merging
for df in [books, authors, categories, course_books]:
    if "book_id" in df.columns:
        df["book_id"] = df["book_id"].astype("string").str.strip()

def show_missing_file_message(filename):
    st.error(
        f"Could not find data/final/{filename}. "
        "Make sure you run this app from the project folder and that the final CSV exists."
    )


def safe_download(df, filename, label="Download CSV"):
    st.download_button(
        label=label,
        data=df.to_csv(index=False).encode("utf-8-sig"),
        file_name=filename,
        mime="text/csv",
        use_container_width=False,
    )


# A small visual style layer. Streamlit remains responsible for the UI.
st.markdown(
    """
    <style>
    .block-container {padding-top: 2rem; padding-bottom: 2rem;}
    [data-testid="stMetric"] {
        background: #f5f7fb;
        border: 1px solid #e7ebf2;
        padding: 16px 18px;
        border-radius: 12px;
    }
    [data-testid="stSidebar"] {border-right: 1px solid #e8ebf0;}
    .hero {
        padding: 1.35rem 1.5rem;
        border-radius: 16px;
        background: linear-gradient(110deg, #172554, #1d4ed8);
        color: white;
        margin-bottom: 1.2rem;
    }
    .hero p {color: #dbeafe; margin-bottom: 0;}
    </style>
    """,
    unsafe_allow_html=True,
)

with st.sidebar:
    st.title("📚 Library Explorer")
    st.caption("Library Book Metadata Dataset")
    page = st.radio(
        "Navigation",
        [
            "Dashboard",
            "Books Catalog",
            "Course Reading Lists",
            "Authors & Categories",
            "Unresolved Titles",
        ],
    )
    st.divider()
    st.caption("Data source: data/final/")
    st.caption("Read-only interface · CSV exports")


if books.empty:
    show_missing_file_message("books.csv")
    st.stop()


# ---------------------------------------------------------
# DASHBOARD
# ---------------------------------------------------------
if page == "Dashboard":
    st.markdown(
        """
        <div class="hero">
            <h1>Library Metadata Explorer</h1>
            <p>Explore book metadata collected from MIT OpenCourseWare,
            Open Library, and Google Books.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    total_books = len(books)
    total_links = len(course_books)
    total_authors = authors["author"].nunique() if "author" in authors else 0
    total_unresolved = len(unresolved)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Books", f"{total_books:,}")
    c2.metric("Course-book links", f"{total_links:,}")
    c3.metric("Authors", f"{total_authors:,}")
    c4.metric("Unresolved titles", f"{total_unresolved:,}")

    st.subheader("Dataset overview")
    left, right = st.columns(2)

    with left:
        st.markdown("**Books by publication year**")
        if "publication_year" in books:
            years = pd.to_numeric(books["publication_year"], errors="coerce").dropna()
            if not years.empty:
                year_counts = years.astype(int).value_counts().sort_index()
                st.bar_chart(year_counts)
            else:
                st.info("No publication-year values are available.")
        else:
            st.info("The publication_year column is not available.")

    with right:
        st.markdown("**Books by language**")
        if "language" in books:
            language_counts = (
                books["language"].replace("", "Unknown").value_counts().head(12)
            )
            st.bar_chart(language_counts)
        else:
            st.info("The language column is not available.")

    st.subheader("Metadata snapshot")
    summary_cols = [
        col for col in
        ["title", "authors", "publication_year", "language", "isbn13"]
        if col in books.columns
    ]
    st.dataframe(books[summary_cols].head(10), use_container_width=True, hide_index=True)
    safe_download(books, "books.csv", "Download books.csv")


# ---------------------------------------------------------
# BOOKS CATALOG
# ---------------------------------------------------------
elif page == "Books Catalog":
    st.title("📖 Books Catalog")
    st.write("Search, filter, inspect, and export the final book records.")

    search = st.text_input(
        "Search books",
        placeholder="Enter a title, author, ISBN, or category...",
    )

    filter_col1, filter_col2, filter_col3 = st.columns(3)

    filtered = books.copy()

    if search.strip():
        searchable_cols = [
            col for col in ["title", "authors", "isbn13", "categories", "book_id"]
            if col in filtered.columns
        ]
        mask = pd.Series(False, index=filtered.index)
        for col in searchable_cols:
            mask = mask | filtered[col].astype(str).str.contains(
                search.strip(), case=False, na=False, regex=False
            )
        filtered = filtered[mask]

    with filter_col1:
        if "language" in filtered.columns:
            languages = sorted(
                value for value in filtered["language"].dropna().astype(str).unique()
                if value.strip()
            )
            selected_languages = st.multiselect("Language", languages)
            if selected_languages:
                filtered = filtered[filtered["language"].isin(selected_languages)]

    with filter_col2:
        if "publication_year" in filtered.columns:
            years = pd.to_numeric(filtered["publication_year"], errors="coerce").dropna()
            if not years.empty:
                min_year, max_year = int(years.min()), int(years.max())
                year_range = st.slider(
                    "Publication year",
                    min_value=min_year,
                    max_value=max_year,
                    value=(min_year, max_year),
                )
                numeric_years = pd.to_numeric(filtered["publication_year"], errors="coerce")
                filtered = filtered[
                    numeric_years.between(year_range[0], year_range[1])
                    | numeric_years.isna()
                ]

    with filter_col3:
        if "availability" in filtered.columns:
            availability_values = sorted(
                value for value in filtered["availability"].dropna().astype(str).unique()
                if value.strip()
            )
            selected_availability = st.multiselect("Availability", availability_values)
            if selected_availability:
                filtered = filtered[
                    filtered["availability"].isin(selected_availability)
                ]

    st.caption(f"Showing {len(filtered):,} of {len(books):,} books")
    display_cols = [
        col for col in [
            "title", "authors", "isbn13", "publication_year", "language",
            "categories", "page_count", "availability", "sources"
        ] if col in filtered.columns
    ]
    st.dataframe(
        filtered[display_cols],
        use_container_width=True,
        hide_index=True,
        height=480,
    )
    safe_download(filtered, "filtered_books.csv", "Download filtered results")

    if "title" in filtered.columns and not filtered.empty:
        st.divider()
        st.subheader("Book details")
        selected_title = st.selectbox(
            "Choose a book",
            filtered["title"].astype(str).tolist(),
        )
        selected_rows = filtered[filtered["title"].astype(str) == selected_title]
        if not selected_rows.empty:
            record = selected_rows.iloc[0].fillna("")
            detail_cols = st.columns(2)
            for index, (key, value) in enumerate(record.items()):
                with detail_cols[index % 2]:
                    st.markdown(f"**{key.replace('_', ' ').title()}**")
                    st.write(str(value) if str(value).strip() else "Not available")


# ---------------------------------------------------------
# COURSE READING LISTS
# ---------------------------------------------------------
elif page == "Course Reading Lists":
    st.title("🎓 Course Reading Lists")
    st.write("Explore the MIT OpenCourseWare reading-list citations and their match status.")

    if course_books.empty:
        show_missing_file_message("course_books.csv")
        st.stop()

    if "course_title" in course_books.columns:
        course_options = sorted(course_books["course_title"].dropna().unique().tolist())
        selected_course = st.selectbox("Select a course", ["All courses"] + course_options)
        course_view = course_books.copy()
        if selected_course != "All courses":
            course_view = course_view[course_view["course_title"] == selected_course]
    else:
        course_view = course_books.copy()

    if "status" in course_view.columns:
        statuses = sorted(course_view["status"].dropna().unique().tolist())
        selected_statuses = st.multiselect("Filter by status", statuses)
        if selected_statuses:
            course_view = course_view[course_view["status"].isin(selected_statuses)]

    a, b, c = st.columns(3)
    a.metric("Displayed reading-list items", f"{len(course_view):,}")
    if "status" in course_view.columns:
        b.metric("Resolved", f"{(course_view['status'] == 'resolved').sum():,}")
        c.metric("Flagged", f"{(course_view['status'] == 'flagged').sum():,}")

    course_cols = [
        col for col in [
            "course_title", "cited_title", "cited_author", "cited_year",
            "cited_isbn13", "book_id", "match_method", "match_score",
            "status", "flag_reason", "source_url"
        ] if col in course_view.columns
    ]
    st.dataframe(
        course_view[course_cols],
        use_container_width=True,
        hide_index=True,
        height=480,
        column_config={
            "source_url": st.column_config.LinkColumn("Source URL", display_text="Open source")
        },
    )
    safe_download(course_view, "course_reading_lists.csv", "Download course results")


# ---------------------------------------------------------
# AUTHORS & CATEGORIES
# ---------------------------------------------------------
elif page == "Authors & Categories":
    st.title("✍️ Authors & Categories")
    st.write("Browse the normalized author and subject relationships.")

    tab_authors, tab_categories = st.tabs(["Authors", "Categories"])

    with tab_authors:
        if authors.empty:
            show_missing_file_message("book_authors.csv")
        else:
            author_search = st.text_input("Find an author", key="author_search")
            author_view = authors.copy()
            if author_search.strip() and "author" in author_view.columns:
                author_view = author_view[
                    author_view["author"].astype(str).str.contains(
                        author_search.strip(), case=False, na=False, regex=False
                    )
                ]
            if "book_id" in author_view.columns and "title" in books.columns:
                author_view = author_view.merge(
                    books[["book_id", "title"]], on="book_id", how="left"
                )
            st.caption(f"{len(author_view):,} author-book relationships")
            st.dataframe(author_view, use_container_width=True, hide_index=True)
            safe_download(author_view, "authors.csv", "Download authors")

    with tab_categories:
        if categories.empty:
            show_missing_file_message("book_categories.csv")
        else:
            category_search = st.text_input("Find a category", key="category_search")
            category_view = categories.copy()
            if category_search.strip() and "category" in category_view.columns:
                category_view = category_view[
                    category_view["category"].astype(str).str.contains(
                        category_search.strip(), case=False, na=False, regex=False
                    )
                ]
            if "book_id" in category_view.columns and "title" in books.columns:
                category_view = category_view.merge(
                    books[["book_id", "title"]], on="book_id", how="left"
                )
            st.caption(f"{len(category_view):,} book-category relationships")
            st.dataframe(category_view, use_container_width=True, hide_index=True)
            safe_download(category_view, "categories.csv", "Download categories")


# ---------------------------------------------------------
# UNRESOLVED TITLES
# ---------------------------------------------------------
elif page == "Unresolved Titles":
    st.title("🔎 Unresolved Titles")
    st.write(
        "These reading-list citations were not linked to a book record in the final dataset."
    )

    if unresolved.empty:
        st.success("There are no unresolved titles in the current final dataset.")
    else:
        if "course_title" in unresolved.columns:
            course_filter = st.selectbox(
                "Course",
                ["All courses"] + sorted(unresolved["course_title"].dropna().unique().tolist()),
            )
            unresolved_view = unresolved.copy()
            if course_filter != "All courses":
                unresolved_view = unresolved_view[
                    unresolved_view["course_title"] == course_filter
                ]
        else:
            unresolved_view = unresolved.copy()

        st.metric("Unresolved items displayed", f"{len(unresolved_view):,}")
        unresolved_cols = [
            col for col in [
                "course_title", "cited_title", "cited_author", "cited_year",
                "raw_citation", "flag_reason", "source_url"
            ] if col in unresolved_view.columns
        ]
        st.dataframe(
            unresolved_view[unresolved_cols],
            use_container_width=True,
            hide_index=True,
            height=480,
            column_config={
                "source_url": st.column_config.LinkColumn("Source URL", display_text="Open source")
            },
        )
        safe_download(unresolved_view, "unresolved_titles.csv", "Download unresolved titles")


st.divider()
st.caption("Library Metadata Explorer · Built with Streamlit · Uses the existing final CSV outputs.")
