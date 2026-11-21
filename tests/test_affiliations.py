"""Affiliation helpers (toolkit/affiliations.py): cleaning before export, and
one implementation shared by all modules."""

import pytest

import toolkit.acm_erights.csv_export
import toolkit.acm_erights.xml_export
import toolkit.acm_erights.xml_checks
import toolkit.acm_erights.xml_statistics
import toolkit.previews
from toolkit.affiliations import clean_affiliation_string


# --- Cleaning before export -------------------------------------------------

@pytest.mark.parametrize("raw, expected", [
    ("Kuaishou Technology Co., Ltd.", "Kuaishou Technology Co., Ltd"),
    ("MIT, ", "MIT"),
    (", Stanford University", "Stanford University"),
    (" , Tsinghua University", "Tsinghua University"),
    ("Meta Platforms, Inc.", "Meta Platforms, Inc"),
    ("University of Washington.", "University of Washington"),
    ("..Amazon..", "Amazon"),
    ("Normal University", "Normal University"),
    ("", ""),
    (None, ""),
    ("  Harvard University  ", "Harvard University"),
])
def test_clean_affiliation_string(raw, expected):
    assert clean_affiliation_string(raw) == expected


# --- One shared implementation ----------------------------------------------

def test_one_clean_affiliation_string():
    for module in (toolkit.acm_erights.csv_export, toolkit.acm_erights.xml_export, toolkit.acm_erights.xml_checks,
                   toolkit.acm_erights.xml_statistics, toolkit.previews):
        assert module.clean_affiliation_string is clean_affiliation_string
    assert clean_affiliation_string(None) == ""
    assert clean_affiliation_string(" , Stanford University.") == "Stanford University"


def test_mapping_keys_are_stripped_and_lower_case(tmp_path):
    import json

    from toolkit.affiliations import load_affiliation_mapping

    path = tmp_path / "map.json"
    path.write_text(json.dumps({"affiliations": {" Adobe Inc. ": "Adobe", "MIT": "Massachusetts Institute of Technology"}}))
    assert load_affiliation_mapping(path) == {"adobe inc.": "Adobe", "mit": "Massachusetts Institute of Technology"}
