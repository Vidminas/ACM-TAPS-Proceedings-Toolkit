"""ACM Open members (toolkit/acm_open.py): matching affiliations against the
names on ACM's list, the copy in config/acm_open_members.json, and the script
that updates it from ACM's page."""

import json

import pytest

from make_fixtures import REPO_ROOT as ROOT
from scripts.update_acm_open_members import main as update_members, members_file
from toolkit import AcmOpenMembers, load_acm_open_members
from toolkit.acm_open import name_forms, normalise, participants_from_html

MEMBER_FILE = ROOT / "config" / "acm_open_members.json"


@pytest.fixture(scope="module")
def members():
    return load_acm_open_members(MEMBER_FILE)


# --- Matching rules ------------------------------------------------------------

def test_normalise_ignores_case_accents_punctuation_and_language_of_university():
    assert normalise("Universität Müsterstadt") == normalise("Universitaet Muesterstadt") == "university musterstadt"
    assert normalise("The University of Example at Riverton") == "university of example riverton"
    assert normalise("Town St Mary’s, University of Example") == "town st marys university of example"


def test_name_forms_include_short_forms_of_the_name():
    assert {"university of musterstadt", "musterstadt university", "university musterstadt"} <= name_forms(
        "Universitaetsbibliothek Musterstadt")
    assert {"exaist", "example advanced institute of science and technology"} <= name_forms(
        "Example Advanced Institute of Science and Technology (EXAIST)")
    assert "examplesoft" in name_forms("Examplesoft Inc.")
    assert {"etri", "electronics and telecommunications research institute"} <= name_forms(
        "ETRI - Electronics and Telecommunications Research Institute")
    assert "university of riverton" in name_forms("University of Riverton including Riverton University Central Hospital")
    assert name_forms("National University") == set()   # too general
    assert {"rcu", "riverton city university"} <= name_forms("RCU Riverton City University")
    assert {"rivermet", "river metropolitan university"} <= name_forms("RiverMet - River Metropolitan University")
    assert "fh aachen" in name_forms("FH Aachen - University of Applied Sciences")
    assert {"riverton university", "ubl mda"} <= name_forms("Riverton University UBL-MDA")
    assert "hyderabad" not in name_forms("Anurag University, Hyderabad")          # a place, not a name
    assert "university bangalore" not in name_forms("PES University Bangalore")
    assert "has university" not in name_forms("KADIR HAS University")


def test_a_form_of_several_names_belongs_to_the_name_it_spells_out():
    members = AcmOpenMembers({"UK": ["University of York"], "Canada": ["York University"],
                              "USA": ["CUNY Hunter College", "CUNY Brooklyn College"]})
    assert members.match("University of York") == "University of York"
    assert members.match("York University") == "York University"
    assert members.match("CUNY Hunter College") == "CUNY Hunter College"
    assert members.match("Lehman College, CUNY") == ""   # "CUNY" alone is ambiguous


def test_affiliation_matches_a_name_at_the_start_of_a_part():
    members = AcmOpenMembers({"Testland": ["Victoria University", "University of Riverton", "EXA"]})
    assert members.match("Victoria University, Melbourne") == "Victoria University"
    assert members.match("Victoria University of Wellington") == ""        # another institution
    assert members.match("School of Examples, University of Riverton") == "University of Riverton"
    assert members.match("University of Riverton and Example Center") == "University of Riverton"
    assert members.match("EXA SE") == "EXA"
    assert members.match("Exania University of Milltown") == ""
    assert members.match("Department of Physics University of Riverton") == ""  # not at the start of a part
    assert members.match(None) == "" and members.match("") == ""


def test_alias_no_name_match_and_country_wide_members():
    members = AcmOpenMembers(
        {"Testland": ["TU Riverton Library", "National University"],
         "Kenya": ["Kenya - All academic institutions (provided by Electronic Information for Libraries)"]},
        aliases={"TU Riverton Library": r"riverton university of technology|\btu ?riverton\b"},
        no_name_match=["National University"])
    assert members.match("Riverton University of Technology") == "TU Riverton Library"
    assert members.match("National University") == ""
    kenya = "Kenya - All academic institutions (provided by Electronic Information for Libraries)"
    assert members.match("University of Nairobi", "Kenya") == kenya
    assert members.match("Safaricom", "Kenya") == ""                       # not academic


def test_a_country_wide_entry_covers_only_its_own_place():
    niue = "Niue - All academic institutions (provided by Research4Life)"
    members = AcmOpenMembers({"New Zealand": [niue],
                              "Sudan (the)": ["Sudan - All academic institutions (provided by Research4Life)"],
                              "India": ["One Nation One Subscription (ONOS)"]})
    assert members.match("University of Niue", "Niue") == niue
    assert members.match("Victoria University of Wellington", "New Zealand") == ""   # Niue is listed under NZ
    assert members.match("University of Khartoum", "Sudan (the)").startswith("Sudan")
    assert members.match("Ashoka University", "India") == ""   # ONOS covers only government-funded institutions
    assert members.match("University of Nairobi") == ""                    # no country


def test_aliases_must_name_a_member():
    with pytest.raises(ValueError, match="Nowhere University"):
        AcmOpenMembers({"Testland": ["Somewhere University"]}, aliases={"Nowhere University": "nowhere"})


# --- The copy of ACM's list ---------------------------------------------------------

def test_member_file_holds_acms_list(members):
    data = json.loads(MEMBER_FILE.read_text(encoding="utf-8"))
    assert len(members) > 1900 and len(data["participants"]) > 140
    assert data["listed_on_acm_site"] >= len(members)
    brazil = data["participants"]["Brazil"]
    assert not any("\x81" in n for n in brazil)   # ACM's page has UTF-8 read as Latin-1 in four names
    assert "UNIVERSIDADE TECNOLÓGICA FEDERAL DO PARANÁ (UTFPR)" in brazil


@pytest.mark.parametrize("affiliation, member", [
    ("School of Examples, Delft University of Technology", "TU Delft Library"),
    ("Deltares, Delft", ""),                      # a city is not the university in it
    ("Volvo Cars, Gothenburg", ""),
    ("University of Mannheim, Example.AI", "Universitaetsbibliothek Mannheim"),
    ("Universität Lübeck", "Universitaetsbibliothek Luebeck"),
    ("The University of Texas at Dallas", "University of Texas at Dallas"),
    ("Capitol Technology University", "Capitol Technology University (formerly Capitol College)"),
    ("Aarhus University, Herning", "Aarhus Universitet og Universitetshospital"),
    ("Microsoft Research", "Microsoft Corporation"),
    ("Sapling University of Example", ""),
    ("SOAS University of London", ""),
    ("Victoria University of Wellington", ""),
])
def test_member_file_matches_known_affiliations(members, affiliation, member):
    assert members.match(affiliation) == member


# --- Updating the copy from ACM's page ------------------------------------------------

PAGE = """<html><body><h1>Total Number of Institutions:&nbsp;
    3,053</h1>
<ul class="country-group-list">
 <li class="country-data-group" country-data="Brazil"><span>Brazil</span>
  <ul class="participants-list"><li class="participant-data-group"><ul class="participant-group-list">
   <li>UNIVERSIDADE TECNOL\u00d3GICA FEDERAL DO PARAN\u00c3\u0081 (UTFPR)</li>
   <li>  UNIVERSIDADE DE S\u00c3O PAULO
     (USP) </li>
  </ul></li></ul></li>
 <li class="country-data-group" country-data="Kenya"><span>Kenya</span>
  <ul class="participants-list"><li class="participant-data-group"><ul class="participant-group-list">
   <li>Kenya - All academic institutions (provided by Electronic Information for Libraries)</li>
  </ul></li></ul></li>
</ul>
<footer><ul><li>Contact us</li></ul></footer></body></html>"""


def test_participants_from_html_reads_names_by_country():
    participants, total = participants_from_html(PAGE)
    assert total == 3053
    assert participants == {
        "Brazil": ["UNIVERSIDADE TECNOL\u00d3GICA FEDERAL DO PARAN\u00c1 (UTFPR)",   # repaired
                   "UNIVERSIDADE DE S\u00c3O PAULO (USP)"],
        "Kenya": ["Kenya - All academic institutions (provided by Electronic Information for Libraries)"],
    }


def test_update_script_keeps_aliases_of_listed_names(tmp_path, capsys):
    page, output = tmp_path / "page.html", tmp_path / "members.json"
    page.write_text(PAGE, encoding="utf-8")
    output.write_text(json.dumps({"aliases": {"UNIVERSIDADE DE S\u00c3O PAULO (USP)": r"\busp\b",
                                              "Gone University": "gone"}}), encoding="utf-8")
    assert update_members([str(page), "--output", str(output), "--checked", "2026-12-18"]) == 0
    data = json.loads(output.read_text(encoding="utf-8"))
    assert data["aliases"] == {"UNIVERSIDADE DE S\u00c3O PAULO (USP)": r"\busp\b"}
    assert data["listed_on_acm_site"] == 3053 and data["checked"] == "2026-12-18"
    assert "'Gone University' is no longer on ACM's list" in capsys.readouterr().err
    assert load_acm_open_members(output).match("Universidade de São Paulo") == "UNIVERSIDADE DE S\u00c3O PAULO (USP)"


def test_members_file_rejects_a_page_without_participants(tmp_path):
    page = tmp_path / "page.html"
    page.write_text("<html><body>Just a moment...</body></html>", encoding="utf-8")
    assert update_members([str(page), "--output", str(tmp_path / "out.json")]) == 1
    assert members_file({"X": ["A University"]}, None, {}, "2026-12-18")["participants"] == {"X": ["A University"]}
