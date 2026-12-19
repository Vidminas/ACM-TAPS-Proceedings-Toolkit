"""Affiliation helpers (toolkit/affiliations.py): cleaning, the mapping file and
the split into department and institution."""

import pytest

from toolkit.affiliations import affiliation_detail_problems, clean_affiliation_string, split_affiliation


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


# --- Mapping file -----------------------------------------------------------

def test_mapping_keys_are_stripped_and_lower_case(tmp_path):
    import json

    from toolkit.affiliations import load_affiliation_mapping

    path = tmp_path / "map.json"
    path.write_text(json.dumps({"affiliations": {" Adobe Inc. ": "Adobe", "MIT": "Massachusetts Institute of Technology"}}))
    assert load_affiliation_mapping(path) == {"adobe inc.": "Adobe", "mit": "Massachusetts Institute of Technology"}


# --- Department and institution ---------------------------------------------

@pytest.mark.parametrize("affiliation, expected", [
    ("School of Computing Science, University of Glasgow", ("School of Computing Science", "University of Glasgow")),
    ("University of Glasgow, School of Computing Science", ("School of Computing Science", "University of Glasgow")),
    ("Department of Computer Science, Massachusetts Institute of Technology",
     ("Department of Computer Science", "Massachusetts Institute of Technology")),
    ("Institute of Computing Technology, Chinese Academy of Sciences",
     ("Institute of Computing Technology", "Chinese Academy of Sciences")),
    (" , University of Glasgow.", ("", "University of Glasgow")),
    ("Max Planck Institute for Informatics, Saarbrücken", ("", "Max Planck Institute for Informatics, Saarbrücken")),
    ("Microsoft Research, Redmond", ("", "Microsoft Research, Redmond")),
    ("Dept. of CS, University of X, Glasgow, UK", ("", "Dept. of CS, University of X, Glasgow, UK")),
    (None, ("", "")),
])
def test_split_affiliation(affiliation, expected):
    assert split_affiliation(affiliation) == expected


def test_a_department_that_splits_is_not_a_problem():
    assert affiliation_detail_problems("School of Computing Science, University of Glasgow", "UK") == []
    assert affiliation_detail_problems("School of Research Methods, University of X") == [
        "may include a department or a second institution that the export cannot separate"]


@pytest.mark.parametrize("affiliation", [
    "Max Planck Institute for Informatics, Saarland University",
    "University of Glasgow, Alan Turing Institute",
    "Ant Group, Zhejiang University",
    "London School of Economics, University of London",
])
def test_independent_organisations_are_not_departments(affiliation):
    assert split_affiliation(affiliation) == ("", affiliation)
    assert affiliation_detail_problems(affiliation)


def test_company_suffix_is_not_an_institution():
    assert split_affiliation("Alibaba Group, Inc.") == ("", "Alibaba Group, Inc")


def test_exports_write_the_department_in_its_own_field(tmp_path):
    import xml.etree.ElementTree as ET

    from toolkit.acm_erights.csv_export import erights_row
    from toolkit.acm_erights.xml_export import export_to_xml
    from toolkit.model import Author, Paper, ProceedingsExport, Track

    author = Author(first_name="Ada", last_name="Example", email="ada@example.com", country="United Kingdom",
                    affiliation="School of Computing Science, University of Glasgow")
    paper = Paper(submission_id=1, title="Paper", authors=[author], track_name="Track",
                  section_name="Section", paper_type="Type")
    row = erights_row("1234567", paper, author, 1)
    assert row[15:17] == ["School of Computing Science", "University of Glasgow"]

    export = ProceedingsExport()
    export.tracks.append(Track(original_name="Track", section_name="Section", papers=[paper]))
    export_to_xml(export, str(tmp_path / "out.xml"))
    affiliation = ET.parse(tmp_path / "out.xml").getroot().find("paper/authors/author/affiliations/affiliation")
    assert affiliation.findtext("department") == "School of Computing Science"
    assert affiliation.findtext("institution") == "University of Glasgow"


def test_two_names_joined_by_an_ampersand_may_be_two_institutions():
    assert "may combine several institutions" in affiliation_detail_problems("Examplesoft & Samplecorp")
    assert "may combine several institutions" not in affiliation_detail_problems("Example-Satellite GmbH & Co. KG")
    assert "may combine several institutions" in affiliation_detail_problems("University of Riverton and Example Center GmbH")
