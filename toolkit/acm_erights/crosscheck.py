"""
Output cross-checks
===================

Independent checks of a generated file against the raw EasyChair export,
run after every export. They catch problems in the conversion itself, as
opposed to the data-quality issues reported by the loader.

- check_xml_against_source: right set of papers, author order matches
  Submissions.Authors, departments/institutions/countries match the Authors rows,
  exactly one contact author per paper.
- check_csv_against_source: the same comparison for an eRights CSV file.
  (check_erights_csv, in csv_export.py, checks the format of the CSV files.)

Each returns a list of problem strings (empty means the check passed).
"""

import csv
import html
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from typing import Dict, List, Optional

from ..affiliations import split_affiliation
from ..easychair.load import accepted_submissions
from ..easychair.read import Source, clean_text, drop_deleted, read_easychair
from ..easychair.rules import ConferenceConfig, normalize
from .csv_export import ERIGHTS_CSV_COLUMNS
from .xml_checks import contact_author_problems


def names_in_order(names: List[str], authors_str: str) -> bool:
    """
    True if each name occurs in the Submissions.Authors text after the
    previous one. Searching the text, rather than splitting it on commas,
    keeps names that contain a comma (e.g. 'Martin King, Jr.') intact.
    """
    text = normalize(authors_str)
    position = 0
    for name in names:
        found = text.find(name, position)
        if found < 0:
            return False
        position = found + len(name)
    return True


def check_xml_against_source(
    source: Source,
    config: ConferenceConfig,
    xml_file,
    paper_ids=None,
    affiliation_mapping: Optional[Dict[str, str]] = None,
    track_filter: Optional[str] = None,
) -> List[str]:
    """
    Compare an ACM XML file with the EasyChair export it was made from.

    Args:
        paper_ids: restrict the expected set (e.g. a single re-issued paper)
        affiliation_mapping: the same mapping passed to the loader, if any
        track_filter: the same track passed to the loader, if any
    """
    root = ET.parse(xml_file).getroot()
    papers = [
        (paper.findtext("event_tracking_number", ""), paper.findtext("paper_title", ""), [
            {
                "name": normalize(f"{a.findtext('first_name', '')} {a.findtext('last_name', '')}"),
                "email": a.findtext("email_address", ""),
                "department": a.findtext("affiliations/affiliation/department", ""),
                "institution": a.findtext("affiliations/affiliation/institution", ""),
                "country": a.findtext("affiliations/affiliation/country", ""),
            }
            for a in paper.findall("authors/author")
        ])
        for paper in root.findall("paper")
    ]
    return contact_author_problems(root) + _compare_with_source(
        papers, source, config, paper_ids, affiliation_mapping, track_filter)


def check_csv_against_source(
    source: Source,
    config: ConferenceConfig,
    csv_file,
    paper_ids=None,
    affiliation_mapping: Optional[Dict[str, str]] = None,
    track_filter: Optional[str] = None,
) -> List[str]:
    """
    Compare an eRights CSV file that has all papers with the EasyChair export
    it was made from. The arguments are those of check_xml_against_source().
    """
    papers: Dict[str, tuple] = {}
    with open(csv_file, encoding="utf-8", newline="") as f:
        for row in csv.reader(f):
            if len(row) != ERIGHTS_CSV_COLUMNS:
                continue  # check_erights_csv() reports it
            row = [html.unescape(value) for value in row]  # the CSV writes non-ASCII as &#NNN;
            _, _, authors = papers.setdefault(row[1], (row[1], row[3], []))
            authors.append({"name": normalize(f"{row[5]} {row[7]}"), "email": row[14],
                            "department": row[15], "institution": row[16], "country": row[19]})
    return _compare_with_source(list(papers.values()), source, config, paper_ids, affiliation_mapping, track_filter)


def _compare_with_source(papers, source, config, paper_ids, affiliation_mapping, track_filter) -> List[str]:
    """Compare papers, as (tracking number, title, authors), with the EasyChair export."""
    mapping = affiliation_mapping or {}
    submissions_df, authors_df = read_easychair(source)
    submissions_df, _ = drop_deleted(submissions_df)
    if track_filter:
        submissions_df = submissions_df[submissions_df["Track name"] == track_filter]
    accepted = accepted_submissions(submissions_df, config)
    accepted = accepted[[config.categorize(row) is not None for _, row in accepted.iterrows()]]
    if paper_ids is not None:
        accepted = accepted[accepted["#"].isin(set(paper_ids))]
    expected = {int(row["#"]): row for _, row in accepted.iterrows()}

    problems: List[str] = []
    found = set()
    for tracking, title, authors in papers:
        digits = re.findall(r"\d+", tracking)
        if not digits:
            problems.append(f"Paper '{title}': no numeric event tracking number")
            continue
        paper_id = int(digits[-1])
        found.add(paper_id)
        if paper_id not in expected:
            problems.append(f"Paper #{paper_id}: in the output but not an accepted, categorised submission")
            continue

        names = [a["name"] for a in authors]

        authors_str = expected[paper_id].get("Authors", "")
        if isinstance(authors_str, str) and authors_str.strip() and not names_in_order(names, authors_str):
            problems.append(
                f"Paper #{paper_id}: author order {names} does not match Submissions.Authors '{clean_text(authors_str)}'"
            )

        rows = authors_df[authors_df["Submission #"] == paper_id]
        raw = defaultdict(list)  # two co-authors can have the same name
        for _, r in rows.iterrows():
            raw[normalize(f"{clean_text(r['First name'])} {clean_text(r['Last name'])}")].append(r)
        if len(rows) != len(authors):
            problems.append(f"Paper #{paper_id}: {len(authors)} authors in the output, {len(rows)} in EasyChair")
        for name, author in zip(names, authors):
            same_name = raw[name]
            if not same_name:
                continue
            position = next((i for i, r in enumerate(same_name) if normalize(clean_text(r["Email"])) == author["email"]), 0)
            row = same_name.pop(position)
            raw_affiliation = clean_text(row.get("Affiliation", ""))
            raw_affiliation = mapping.get(raw_affiliation.lower(), raw_affiliation)
            raw_department, raw_institution = split_affiliation(raw_affiliation)
            department, institution = author["department"], author["institution"]
            # Empty source values may legitimately be filled from the same author's other papers
            if raw_institution and (department, institution) != (raw_department, raw_institution):
                problems.append(
                    f"Paper #{paper_id}, {name}: department/institution '{department}' / '{institution}' "
                    f"!= EasyChair '{raw_department}' / '{raw_institution}'"
                )
            raw_country = clean_text(row.get("Country", ""))
            country = author["country"]
            if raw_country and country != raw_country:
                problems.append(f"Paper #{paper_id}, {name}: country '{country}' != EasyChair '{raw_country}'")

    for paper_id in sorted(set(expected) - found):
        problems.append(f"Paper #{paper_id}: accepted and categorised but missing from the output")
    return problems


