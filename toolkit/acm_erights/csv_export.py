"""
ACM eRights CSV
===============

Writes the ACM Enhanced CSV format (36 columns, no header row): one file for
each paper type and one file for all papers. check_erights_csv() checks a
written file.

Usage:
    from toolkit.acm_erights.csv_export import export_to_erights_csv

    export_to_erights_csv(proceedings_export, "out/", event_id="1234567", config=config)
"""

import csv
import logging
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional

from ..affiliations import clean_affiliation_string
from ..easychair.rules import ConferenceConfig
from ..model import Author, Paper, ProceedingsExport
from .xml_export import format_date


def clean_csv_text(text: Optional[str]) -> str:
    """Remove characters that break CSV/ACM ingest (from the CHIIR 2026 converter)."""
    if not text:
        return ""
    text = text.replace("", "")   # Apple logo
    text = text.replace(" ", " ")  # Line separator
    text = text.replace(" ", " ")  # Paragraph separator
    return text


ERIGHTS_CSV_COLUMNS = 36


def erights_row(event_id: str, paper: Paper, author: Author, seq: int) -> List[str]:
    """Assemble a single 36-column ACM eRights row (Enhanced CSV format, 2024+)."""
    return [
        event_id,                                   # 1  Event ID
        paper.event_tracking_number or str(paper.submission_id),  # 2  Paper ID
        paper.paper_type,                           # 3  Paper type
        clean_csv_text(paper.title),                # 4  Title
        "",                                         # 5  Prefix
        clean_csv_text(author.first_name),          # 6  First name
        "",                                         # 7  Middle name
        clean_csv_text(author.last_name),           # 8  Last name
        "",                                         # 9  Suffix
        str(seq),                                   # 10 Author sequence
        "Y" if author.is_corresponding else "N",    # 11 Corresponding author
        "",                                         # 12 ACM profile ID
        "",                                         # 13 ACM client number
        "",                                         # 14 ORCID
        author.email or "",                         # 15 Email
        "",                                         # 16 Department/school/lab
        clean_csv_text(clean_affiliation_string(author.affiliation)),  # 17 Institution
        "",                                         # 18 City
        "",                                         # 19 State/province
        author.country or "",                       # 20 Country
        "", "", "", "", "",                         # 21–25 Secondary affiliation fields
        paper.section_name,                         # 26 Section title
        "",                                         # 27 Section seq no
        "",                                         # 28 Published article number
        "",                                         # 29 Start page
        "",                                         # 30 End page
        "",                                         # 31 Article seq no
        format_date(paper.submitted_date),          # 32 Submission date
        format_date(paper.approval_date),           # 33 Approval date
        "EasyChair",                                # 34 Source
        clean_csv_text(paper.abstract),             # 35 Abstract
        "",                                         # 36 Role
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
    """Check column count and exactly one corresponding author per paper."""
    problems: List[str] = []
    contacts = defaultdict(int)
    with open(Path(csv_file), encoding="utf-8", newline="") as f:
        for line_no, row in enumerate(csv.reader(f), start=1):
            if len(row) != ERIGHTS_CSV_COLUMNS:
                problems.append(f"{Path(csv_file).name} line {line_no}: {len(row)} columns (expected {ERIGHTS_CSV_COLUMNS})")
                continue
            contacts[row[1]] += row[10] == "Y"
    for paper_id, count in contacts.items():
        if count != 1:
            problems.append(f"{Path(csv_file).name}: paper {paper_id} has {count} corresponding authors (expected 1)")
    return problems
