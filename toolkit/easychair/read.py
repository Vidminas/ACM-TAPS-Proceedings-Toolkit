"""
Read an EasyChair export
========================

Reads one of the two EasyChair downloads into two DataFrames with one set of
column names. Both downloads are in EasyChair at Conference → Conference data
download, and both give the same result:

- the Excel workbook with the sheets 'Submissions' and 'Authors'
- the CSV pair: submission.csv and author.csv
"""

from pathlib import Path
from typing import Dict, Sequence, Tuple, Union

import pandas as pd

from ..workbook import open_workbook

Source = Union[str, Path, Sequence[Union[str, Path]]]


# Lower-cased EasyChair header (Excel or CSV variant) → canonical column name
SUBMISSION_COLUMNS = {
    "#": "#",
    "id": "#",
    "track name": "Track name",
    "track": "Track name",
    "title": "Title",
    "authors": "Authors",
    "submitted": "Submitted",
    "submission date": "Submitted",
    "last updated": "Last updated",
    "updated": "Last updated",
    "form fields": "Form fields",
    "keywords": "Keywords",
    "decision": "Decision",
    "abstract": "Abstract",
    "approval date": "Approval date",
    "deleted": "Deleted",
}


AUTHOR_COLUMNS = {
    "submission #": "Submission #",
    "first name": "First name",
    "last name": "Last name",
    "email": "Email",
    "country": "Country",
    "affiliation": "Affiliation",
    "organization": "Affiliation",
    "organisation": "Affiliation",
    "institution": "Affiliation",
    "web page": "Web page",
    "person #": "Person #",
    "corresponding?": "Corresponding?",
    "corresponding author": "Corresponding?",
    "corresponding": "Corresponding?",
}


# Values EasyChair uses to tick a box (corresponding author, deleted submission)
TICK_MARKS = {"✔", "✓", "yes", "y", "true", "1", "x"}


def is_ticked(value) -> bool:
    return pd.notna(value) and str(value).strip().lower() in TICK_MARKS


def clean_text(x) -> str:
    """Remove line feeds, tabs, and extra whitespace."""
    if pd.isna(x):
        return ""
    return " ".join(str(x).split())


def _normalize_columns(df: pd.DataFrame, mapping: Dict[str, str]) -> pd.DataFrame:
    """Rename known headers to canonical names; leave other columns untouched."""
    renames = {}
    for col in df.columns:
        canonical = mapping.get(str(col).strip().lower())
        if canonical and canonical not in renames.values() and canonical not in df.columns.drop(col):
            renames[col] = canonical
    return df.rename(columns=renames)


def _read_csv(path: Union[str, Path]) -> pd.DataFrame:
    """Read an EasyChair CSV, falling back to mac_roman when it is not UTF-8."""
    try:
        return pd.read_csv(path, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    except UnicodeDecodeError:
        return pd.read_csv(path, encoding="mac_roman", dtype=str, keep_default_na=False)


def read_easychair(source: Source) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Read an EasyChair export into (submissions_df, authors_df) with canonical
    column names.

    Args:
        source: path to the Excel workbook, or a (submission.csv, author.csv) pair

    Raises:
        FileNotFoundError: If an input file is missing
        ValueError: If the input is not one of the supported shapes
    """
    if isinstance(source, (str, Path)):
        path = Path(source)
        if not path.exists():
            raise FileNotFoundError(f"EasyChair export not found: {path}")
        if path.suffix.lower() not in (".xlsx", ".xls"):
            raise ValueError(
                f"{path.name}: expected an Excel workbook, or a (submission.csv, author.csv) pair"
            )
        excel = open_workbook(path)
        try:
            submissions_df = pd.read_excel(excel, "Submissions")
            authors_df = pd.read_excel(excel, "Authors")
        except ValueError as e:
            raise ValueError(f"Error reading Excel sheets: {e}")
    else:
        paths = [Path(p) for p in source]
        if len(paths) != 2:
            raise ValueError("Expected exactly two CSV files: submission.csv and author.csv")
        for path in paths:
            if not path.exists():
                raise FileNotFoundError(f"EasyChair export not found: {path}")
        submissions_df, authors_df = _read_csv(paths[0]), _read_csv(paths[1])

    submissions_df = _normalize_columns(submissions_df, SUBMISSION_COLUMNS)
    authors_df = _normalize_columns(authors_df, AUTHOR_COLUMNS)
    # Some author CSVs label the submission number plain '#'
    if "Submission #" not in authors_df.columns and "#" in authors_df.columns:
        authors_df = authors_df.rename(columns={"#": "Submission #"})

    for name, df, required in (
        ("Submissions", submissions_df, ["#", "Title", "Decision"]),
        ("Authors", authors_df, ["Submission #", "First name", "Last name"]),
    ):
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise KeyError(f"{name} data is missing columns {missing}. Found: {list(df.columns)}")

    submissions_df["#"] = pd.to_numeric(submissions_df["#"], errors="coerce")
    submissions_df = submissions_df.dropna(subset=["#"])
    submissions_df["#"] = submissions_df["#"].astype(int)
    authors_df["Submission #"] = pd.to_numeric(authors_df["Submission #"], errors="coerce")
    authors_df = authors_df.dropna(subset=["Submission #"])
    authors_df["Submission #"] = authors_df["Submission #"].astype(int)

    for col in ("Email", "Affiliation", "Country", "Web page", "Corresponding?"):
        if col not in authors_df.columns:
            authors_df[col] = ""

    return submissions_df.reset_index(drop=True), authors_df.reset_index(drop=True)


def drop_deleted(submissions_df: pd.DataFrame) -> Tuple[pd.DataFrame, int]:
    """
    Remove the submissions that EasyChair keeps in the export with a tick in
    'Deleted'. Returns the remaining rows and how many were removed.
    """
    if "Deleted" not in submissions_df.columns:
        return submissions_df, 0
    deleted = submissions_df["Deleted"].map(is_ticked)
    return submissions_df[~deleted].reset_index(drop=True), int(deleted.sum())
