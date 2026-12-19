"""
ACM proceedings toolkit (EasyChair → ACM eRights/TAPS)
======================================================

- easychair/: read the EasyChair export, the yearly rules, and the loader
- model.py: the Pydantic models (Author, Paper, Track, ProceedingsExport)
- affiliations.py: affiliation cleaning, checks and the affiliation map
- acm_erights/: eRights CSV and XML, cross-checks, and analysis of eRights XML files
- frontmatter/: table of contents, Word lists of papers and of the committee
- previews.py: heading previews, paper lists and the summary
- workbook.py: opens Excel workbooks (EasyChair, TAPS, committee files)

Usage:
    from toolkit import ConferenceConfig, load_easychair_data, export_to_xml

    export = load_easychair_data("export.xlsx", ConferenceConfig.from_json("config/chiir2027.json"))
    export_to_xml(export, "output.xml")
"""

from .acm_erights.crosscheck import check_csv_against_source, check_xml_against_source
from .acm_erights.csv_export import check_erights_csv, export_to_erights_csv
from .acm_erights.xml_export import export_to_xml
from .acm_open import AcmOpenMembers, load_acm_open_members
from .author_emails import author_emails, send_author_emails, write_email_preview, write_eml_drafts
from .affiliations import affiliation_detail_problems, load_affiliation_mapping, several_institutions
from .easychair.load import load_easychair_data
from .easychair.read import read_easychair
from .easychair.rules import CategoryRule, ConferenceConfig, PaperType
from .model import (
    Author,
    Paper,
    ProceedingsExport,
    Track,
    ValidationIssue,
    validate_author_name_consistency,
    validate_proceedings_export,
)
from .previews import export_preview, export_to_text, heading_previews, print_summary

__all__ = [
    "Author",
    "CategoryRule",
    "ConferenceConfig",
    "Paper",
    "PaperType",
    "ProceedingsExport",
    "Track",
    "ValidationIssue",
    "affiliation_detail_problems",
    "author_emails",
    "check_csv_against_source",
    "check_erights_csv",
    "check_xml_against_source",
    "export_preview",
    "export_to_erights_csv",
    "export_to_text",
    "export_to_xml",
    "heading_previews",
    "AcmOpenMembers",
    "load_acm_open_members",
    "load_affiliation_mapping",
    "load_easychair_data",
    "print_summary",
    "read_easychair",
    "send_author_emails",
    "several_institutions",
    "validate_author_name_consistency",
    "validate_proceedings_export",
    "write_email_preview",
    "write_eml_drafts",
]
