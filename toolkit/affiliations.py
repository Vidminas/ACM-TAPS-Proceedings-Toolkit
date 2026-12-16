"""
Affiliation helpers
===================

- clean_affiliation_string: strips stray punctuation from an affiliation.
- split_affiliation: separates a department from the institution, for the
  department and institution fields of eRights.
- affiliation_detail_problems: finds affiliations that give a bad TAPS heading.
- load_affiliation_mapping: reads config/affiliations_mapping.json (for its
  rules, see config/README.md).
"""

import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union


def clean_affiliation_string(affiliation_str: Optional[str]) -> str:
    """
    Strip whitespace and leading/trailing punctuation from an affiliation.

    Handles common data quality issues like:
    - ", Tsinghua University" → "Tsinghua University"
    - "MIT, " → "MIT"
    - " , Stanford University" → "Stanford University"

    Args:
        affiliation_str: Raw affiliation string

    Returns:
        str: Cleaned affiliation string ("" for None or empty input)
    """
    if not affiliation_str:
        return ""

    cleaned = affiliation_str.strip()

    # Keep stripping until no more leading/trailing punctuation+whitespace
    while cleaned and cleaned[0] in '.,;:-_':
        cleaned = cleaned[1:].strip()
    while cleaned and cleaned[-1] in '.,;:-_':
        cleaned = cleaned[:-1].strip()

    return cleaned


def load_affiliation_mapping(path: Union[str, Path]) -> Dict[str, str]:
    """
    Load affiliation canonicalisation from JSON shaped {"affiliations": {...}}
    (same file as scripts/scan_committee.py --mappings). Keys match case-insensitively.
    """
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {k.strip().lower(): v for k, v in (data.get("affiliations") or {}).items()}


_ADDRESS_WORDS = re.compile(
    r"\b(street|st\.|road|rd\.|avenue|ave\.?|boulevard|blvd|lane|drive|strasse|straße|"
    r"rue|via|calle|building|floor|room|suite|p\.?\s?o\.?\s?box|zip|postcode|postal code)\b",
    re.IGNORECASE,
)


_UNIT_WORDS = re.compile(r"\b(department|dept\.?|school|faculty|institute|centre|center|lab|laboratory|group)\b",
                         re.IGNORECASE)


_ORGANISATION_WORDS = re.compile(
    r"universit|college|polytechnic|institute of technology|academy|inc\b|ltd\b|gmbh|corporation|research",
    re.IGNORECASE,
)


_POSTCODE =re.compile(r"\b\d{4,6}\b|\b[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}\b")


MAX_AFFILIATION_LENGTH = 100


# Clear parts of an organisation. "Group", "Centre", "... Institute" and "...
# School" are not here: they can be independent (Ant Group, Alan Turing Institute).
_DEPARTMENT = re.compile(r"^(the\s+)?(graduate\s+)?(department|dept|school|faculty|institute\s+of)\b"
                         r"|\b(department|dept\.?|faculty)$", re.IGNORECASE)


# "Alibaba Group, Inc": the second part is not an organisation on its own
_LEGAL_SUFFIX = re.compile(r"^(inc|ltd|gmbh|corporation)\.?$", re.IGNORECASE)


def _is_department(part: str) -> bool:
    return bool(_DEPARTMENT.search(part)) and not _ORGANISATION_WORDS.search(part)


def _is_organisation(part: str) -> bool:
    return bool(_ORGANISATION_WORDS.search(part)) and not _LEGAL_SUFFIX.search(part)


def split_affiliation(affiliation: Optional[str]) -> Tuple[str, str]:
    """
    Split an affiliation into (department, institution).

    The split occurs only for two parts with a comma between them, where one
    part is clearly a department ("Department of", "School of", "Faculty of",
    "Institute of", "... Department") and the other part is an organisation
    (university, college, company or research organisation):

    - "School of Computing Science, University of Glasgow"
      -> ("School of Computing Science", "University of Glasgow")
    - "University of Glasgow, School of Computing Science" -> the same
    - "University of Glasgow" -> ("", "University of Glasgow")

    All other affiliations stay in the institution, without change. A centre,
    group or institute can be independent, so it is not separated.
    """
    cleaned = clean_affiliation_string(affiliation)
    parts = [p.strip() for p in cleaned.split(",")]
    if len(parts) == 2 and all(parts):
        first, second = parts
        if _is_department(first) and _is_organisation(second):
            return first, second
        if _is_department(second) and _is_organisation(first):
            return second, first
    return "", cleaned


def affiliation_detail_problems(affiliation: Optional[str], country: Optional[str] = None) -> List[str]:
    """
    Reasons why an affiliation may print as more than authors expect.

    TAPS prints the eRights affiliation in the paper heading, so anything
    beyond the institution (address, country, a second institution) ends up
    there too. A department that split_affiliation() can separate goes into
    the department field and is not a problem.
    """
    if not affiliation:
        return []
    problems = []
    parts = [p.strip() for p in affiliation.split(",") if p.strip()]
    if len(parts) >= 3:
        problems.append(f"{len(parts)} comma-separated parts")
    elif (len(parts) == 2 and not split_affiliation(affiliation)[0]
          and any(_UNIT_WORDS.search(x) and _is_organisation(y) for x, y in (parts, parts[::-1]))):
        problems.append("may include a department or a second institution that the export cannot separate")
    if _ADDRESS_WORDS.search(affiliation):
        problems.append("looks like a postal address")
    if _POSTCODE.search(affiliation):
        problems.append("contains a postcode or long number")
    if country and len(parts) > 1 and parts[-1].lower() == country.strip().lower():
        problems.append("repeats the country")
    if re.search(r"[;/|]|\s&\s", affiliation):
        problems.append("may combine several institutions")
    if "@" in affiliation or "http" in affiliation.lower() or "www." in affiliation.lower():
        problems.append("contains an email or URL")
    if len(affiliation) > MAX_AFFILIATION_LENGTH:
        problems.append(f"longer than {MAX_AFFILIATION_LENGTH} characters")
    return problems
