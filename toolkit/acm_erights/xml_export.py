"""
ACM XML
=======

Writes a ProceedingsExport as the Sheridan 'erights_record' XML format.

Usage:
    from toolkit.acm_erights.xml_export import export_to_xml

    export_to_xml(proceedings_export, "output.xml")
"""

import logging
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Optional

from ..affiliations import clean_affiliation_string
from ..model import ProceedingsExport


def indent_xml(elem, level=0):
    """
    Add pretty-printing indentation to XML elements.

    Args:
        elem: XML Element to indent
        level: Current indentation level (default: 0)
    """
    i = "\n" + level * "  "
    if len(elem):
        if not elem.text or not elem.text.strip():
            elem.text = i + "  "
        for child in elem:
            indent_xml(child, level + 1)
        if not child.tail or not child.tail.strip():
            child.tail = i
    if level and (not elem.tail or not elem.tail.strip()):
        elem.tail = i


def format_date(dt: Optional[datetime]) -> str:
    """
    Convert datetime to ACM format (DD-MON-YYYY).

    Args:
        dt: datetime object

    Returns:
        Formatted date string (e.g., "09-APR-2026") or empty string if None
    """
    if dt is None:
        return ""
    return dt.strftime("%d-%b-%Y").upper()


def export_to_xml(
    export: ProceedingsExport,
    output_file: str,
    source: str = "EasyChair",
    logger: Optional[logging.Logger] = None
) -> None:
    """
    Export proceedings to ACM/Sheridan XML format.

    Args:
        export: Validated ProceedingsExport object
        output_file: Output XML file path
        source: Source system name
        logger: Optional logger instance
    """
    if logger is None:
        logger = logging.getLogger(__name__)

    logger.info("Generating ACM XML...")

    # Create XML root
    root = ET.Element("erights_record")
    parent = ET.SubElement(root, "parent_data")
    ET.SubElement(parent, "proceeding").text = export.proceeding_id or ""
    ET.SubElement(parent, "volume").text = ""
    ET.SubElement(parent, "issue").text = ""
    ET.SubElement(parent, "issue_date").text = ""
    ET.SubElement(parent, "source").text = source

    paper_seq = 1

    # Process each track and paper
    for track in export.tracks:
        for paper in track.papers:
            paper_xml = ET.SubElement(root, "paper")

            # Paper metadata
            ET.SubElement(paper_xml, "paper_type").text = paper.paper_type
            ET.SubElement(paper_xml, "art_submission_date").text = format_date(paper.submitted_date)
            ET.SubElement(paper_xml, "art_approval_date").text = format_date(paper.approval_date)
            ET.SubElement(paper_xml, "paper_title").text = paper.title

            # Event tracking number (prefix from the conference config)
            ET.SubElement(paper_xml, "event_tracking_number").text = (
                paper.event_tracking_number or f"paper{paper.submission_id}"
            )
            ET.SubElement(paper_xml, "published_article_number").text = ""
            ET.SubElement(paper_xml, "start_page").text = ""
            ET.SubElement(paper_xml, "end_page").text = ""

            # Authors
            authors_xml = ET.SubElement(paper_xml, "authors")

            for author_seq, author in enumerate(paper.authors, start=1):
                author_xml = ET.SubElement(authors_xml, "author")

                # Author name
                ET.SubElement(author_xml, "prefix").text = ""
                ET.SubElement(author_xml, "first_name").text = author.first_name
                ET.SubElement(author_xml, "middle_name").text = ""
                ET.SubElement(author_xml, "last_name").text = author.last_name
                ET.SubElement(author_xml, "suffix").text = ""

                # Affiliations
                affiliations_xml = ET.SubElement(author_xml, "affiliations")
                affiliation_xml = ET.SubElement(affiliations_xml, "affiliation")

                # No parsing - just map Affiliation to institution
                ET.SubElement(affiliation_xml, "department").text = ""
                ET.SubElement(affiliation_xml, "institution").text = clean_affiliation_string(author.affiliation)
                ET.SubElement(affiliation_xml, "city").text = ""
                ET.SubElement(affiliation_xml, "state_province").text = ""
                ET.SubElement(affiliation_xml, "country").text = author.country or ""
                ET.SubElement(affiliation_xml, "sequence_no").text = "1"

                # Author metadata
                ET.SubElement(author_xml, "email_address").text = author.email or ""
                ET.SubElement(author_xml, "sequence_no").text = str(author_seq)
                ET.SubElement(author_xml, "contact_author").text = "Y" if author.is_corresponding else "N"
                ET.SubElement(author_xml, "ACM_profile_id").text = ""
                ET.SubElement(author_xml, "ACM_client_no").text = ""
                ET.SubElement(author_xml, "ORCID").text = ""
                ET.SubElement(author_xml, "role").text = "author"

            # Paper section and sequence
            ET.SubElement(paper_xml, "section").text = paper.section_name
            ET.SubElement(paper_xml, "sequence_no").text = str(paper_seq)

            paper_seq += 1

    # Write XML
    indent_xml(root)
    tree = ET.ElementTree(root)
    tree.write(output_file, encoding="utf-8", xml_declaration=True)

    logger.info(f"✓ XML generated: {output_file}")


