"""
ACM eRights CSV
===============

Writes the ACM eRights CSV format (35 columns, no header row): one file for
each paper type and one file for all papers. check_erights_csv() checks a
written file.

The fields and their rules come from ACM's "Article Types for ACM Sponsored and
ICPS Conference Proceedings" (11 Dec 2026, see ACM_ARTICLE_TYPES in
toolkit/easychair/rules.py):

- paper_type is an ACM article type (the acm_type of the config), not the
  name of the paper type in the proceedings
- contact_author is 'yes' or 'no'
- dates are MM/DD/YYYY
- characters outside ASCII are decimal HTML codes (e.g. 'ğ' -> '&#287;'),
  because ACM does not convert all of them correctly

Usage:
    from toolkit.acm_erights.csv_export import export_to_erights_csv

    export_to_erights_csv(proceedings_export, "out/", event_id="1234567", config=config)
"""

import csv
import logging
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from ..easychair.rules import ACM_ARTICLE_TYPES, ConferenceConfig
from ..model import Author, Paper, ProceedingsExport


def clean_csv_text(text: Optional[str]) -> str:
    """
    Remove characters that break CSV/ACM ingest (from the CHIIR 2026 converter)
    and write each character outside ASCII as a decimal HTML code.
    """
    if not text:
        return ""
    text = text.replace("\uf8ff", "")   # Apple logo
    text = text.replace("\u2028", " ")  # Line separator
    text = text.replace("\u2029", " ")  # Paragraph separator
    return "".join(c if ord(c) < 128 else f"&#{ord(c)};" for c in text)


def format_csv_date(dt: Optional[datetime]) -> str:
    """MM/DD/YYYY, e.g. '04/09/2026', or '' if there is no date."""
    return dt.strftime("%m/%d/%Y") if dt else ""


ERIGHTS_CSV_COLUMNS = 35


def erights_row(event_id: str, paper: Paper, author: Author, seq: int) -> List[str]:
    """Assemble a single 35-column ACM eRights row."""
    return [
        event_id,                                   # 1  Event ID
        paper.event_tracking_number or str(paper.submission_id),  # 2  Paper ID
        paper.acm_type,                             # 3  Paper type (ACM article type)
        clean_csv_text(paper.title),                # 4  Title
        "",                                         # 5  Prefix
        clean_csv_text(author.first_name),          # 6  First name
        "",                                         # 7  Middle name
        clean_csv_text(author.last_name),           # 8  Last name
        "",                                         # 9  Suffix
        str(seq),                                   # 10 Author sequence
        "yes" if author.is_corresponding else "no",  # 11 Contact author
        "",                                         # 12 ACM profile ID
        "",                                         # 13 ACM client number
        "",                                         # 14 ORCID
        author.email or "",                         # 15 Email
        clean_csv_text(author.department),          # 16 Department/school/lab
        clean_csv_text(author.institution),         # 17 Institution
        "",                                         # 18 City
        "",                                         # 19 State/province
        clean_csv_text(author.country),             # 20 Country
        "", "", "", "", "",                         # 21–25 Secondary affiliation fields
        clean_csv_text(paper.section_name),         # 26 Section title
        "",                                         # 27 Section seq no
        "",                                         # 28 Published article number
        "",                                         # 29 Start page
        "",                                         # 30 End page
        "",                                         # 31 Article seq no
        format_csv_date(paper.submitted_date),      # 32 Submission date
        format_csv_date(paper.approval_date),       # 33 Approval date
        "EasyChair",                                # 34 Source
        clean_csv_text(paper.abstract),             # 35 Abstract
    ]


def export_to_erights_csv(
    export: ProceedingsExport,
    output_dir: str,
    event_id: str,
    config: ConferenceConfig,
    logger: Optional[logging.Logger] = None
) -> Dict[str, Path]:
    """
    Export to ACM eRights CSV: one file per paper type plus a combined file.

    Files are named '<NAME>-<YEAR>-<file stem>.csv' and '<NAME>-<YEAR>-All-Papers.csv'.
    Like the CHIIR 2026 files, they have no header row.

    Returns:
        Mapping of paper type (and 'All') to the file written
    """
    if logger is None:
        logger = logging.getLogger(__name__)
    if not str(event_id).strip() or str(event_id).lower().startswith("placeholder"):
        raise ValueError("A valid ACM event ID is required (see your eRights confirmation email)")

    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    prefix = f"{config.name}-{config.year}"
    written: Dict[str, Path] = {}
    all_rows: List[List[str]] = []

    logger.info("Generating eRights CSV files...")
    for track in export.tracks:
        paper_type = config.paper_type(track.section_name)
        stem = paper_type.csv_stem if paper_type else track.section_name.replace(" ", "-")
        rows = [
            erights_row(str(event_id), paper, author, seq)
            for paper in track.papers
            for seq, author in enumerate(paper.authors, start=1)
        ]
        path = out / f"{prefix}-{stem}.csv"
        _write_csv(path, rows)
        written[track.section_name] = path
        all_rows.extend(rows)
        logger.info(f"  {path.name:<50} {track.paper_count:>3} papers  ({len(rows)} rows)")

    combined = out / f"{prefix}-All-Papers.csv"
    _write_csv(combined, all_rows)
    written["All"] = combined
    logger.info(f"  {combined.name:<50} {export.total_papers:>3} papers  ({len(all_rows)} rows)")
    return written


def _write_csv(path: Path, rows: List[List[str]]) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        csv.writer(f, quoting=csv.QUOTE_MINIMAL).writerows(rows)


def check_erights_csv(csv_file) -> List[str]:
    """
    Check the rules that make an eRights upload fail: the column count, an ACM
    article type, a last name for each author, one contact author for each
    paper, and a different email for each author of a paper.
    """
    name = Path(csv_file).name
    problems: List[str] = []
    contacts = defaultdict(int)
    emails = defaultdict(list)
    with open(Path(csv_file), encoding="utf-8", newline="") as f:
        for line_no, row in enumerate(csv.reader(f), start=1):
            if len(row) != ERIGHTS_CSV_COLUMNS:
                problems.append(f"{name} line {line_no}: {len(row)} columns (expected {ERIGHTS_CSV_COLUMNS})")
                continue
            if row[2] not in ACM_ARTICLE_TYPES:
                problems.append(f"{name} line {line_no}: '{row[2]}' is not an ACM article type")
            if not row[7].strip():
                problems.append(f"{name} line {line_no}: no last name")
            contacts[row[1]] += row[10] == "yes"
            if row[14]:
                emails[row[1]].append(row[14].lower())
    for paper_id, count in contacts.items():
        if count != 1:
            problems.append(f"{name}: paper {paper_id} has {count} contact authors (expected 1)")
    for paper_id, addresses in emails.items():
        for email in sorted({e for e in addresses if addresses.count(e) > 1}):
            problems.append(f"{name}: paper {paper_id} has two or more authors with the email {email}")
    return problems
