"""The yearly rules (toolkit/easychair/rules.py): each config/chiir*.json loads
and gives the expected paper type for each known track, and paper_type_overrides
splits one EasyChair track into several paper types."""

import json

import pytest
from pydantic import ValidationError

from make_fixtures import CONFIG_2027, REPO_ROOT as ROOT
from make_fixtures import author_row, fixture_config, issues, papers, write_export
from toolkit import ConferenceConfig, check_xml_against_source, export_to_xml, load_easychair_data


# --- The config/chiir*.json files -------------------------------------------

CONFIGS = ROOT / "config"


@pytest.mark.parametrize("path", sorted(CONFIGS.glob("chiir*.json")), ids=lambda p: p.name)
def test_config_file_loads_and_names_its_year(path):
    config = ConferenceConfig.from_json(path)
    assert path.stem == f"{config.name.lower()}{config.year}"


def test_notebook_loads_this_years_config():
    import nbformat

    notebook = nbformat.read(ROOT / "proceedings.ipynb", as_version=4)
    code = "\n".join(c.source for c in notebook.cells if c.cell_type == "code")
    assert 'REPO_ROOT / "config" / "chiir2027.json"' in code


@pytest.mark.parametrize("track, expected", [
    ("Full & Perspective", "Full Paper"),
    ("Short", "Short Paper"),
    ("Industry", "Industry Paper"),
    ("DC", "Doctoral Consortium"),
    ("  short ", "Short Paper"),            # case and extra spaces are ignored
    ("Workshops & Tutorials", None),        # set in paper_type_overrides
    ("Demo, Design & Resource", None),      # set in paper_type_overrides
    ("Short Papers", None),                 # exact names only: no partial matches
    ("CHIIR 2026 DC", None),                # earlier years use their own config
])
def test_2027_track_rules(track, expected):
    config = ConferenceConfig.from_json(CONFIGS / "chiir2027.json")
    assert config.categorize({"#": 1, "Track name": track}) == expected


@pytest.mark.parametrize("track, form_fields, expected", [
    ("CHIIR 2026 PC", "(Category) Resource Paper", "Full Paper"),
    ("CHIIR 2026 PC", "(Category) Demonstration Paper", "Demonstration Paper"),
    ("CHIIR 2026 PC", "(Category) Short Paper", "Short Paper"),
    ("CHIIR 2026 PC", None, "Full Paper"),
    ("CHIIR 2026 DC", None, "Doctoral Consortium"),
    ("CHIIR 2026 Tutorials", None, "Tutorial"),
    ("CHIIR 2026 Workshops", None, "Workshop"),
])
def test_2026_rules(track, form_fields, expected):
    config = ConferenceConfig.from_json(CONFIGS / "chiir2026.json")
    assert config.categorize({"#": 1, "Track name": track, "Form fields": form_fields}) == expected


# --- Paper type overrides: one track, several paper types -------------------

def combined_track_export(tmp_path):
    return write_export(tmp_path, [
        {"#": sid, "Track name": track, "Title": f"Paper {sid}", "Authors": "Ann Lee", "Decision": "accept"}
        for sid, track in [(10, "Workshops & Tutorials"), (11, "Workshops & Tutorials"), (12, "Short")]
    ])


def types(export):
    return {sid: p.paper_type for sid, p in papers(export).items()}


def test_combined_track_is_uncategorised_without_overrides(tmp_path):
    export = load_easychair_data(combined_track_export(tmp_path), fixture_config(overrides={}))
    assert types(export) == {12: "Short Paper"}
    assert sorted(i.paper_id for i in issues(export, "uncategorised")) == [10, 11]


def test_overrides_assign_papers_in_the_combined_track(tmp_path):
    source = combined_track_export(tmp_path)
    cfg = fixture_config(overrides={10: "Workshop", 11: "Tutorial"})
    export = load_easychair_data(source, cfg)
    assert types(export) == {10: "Workshop", 11: "Tutorial", 12: "Short Paper"}
    assert [p.event_tracking_number for t in export.tracks for p in t.papers] == ["sp12", "tp11", "wk10"]
    assert not issues(export, "uncategorised")

    out = tmp_path / "out.xml"
    export_to_xml(export, str(out))
    assert check_xml_against_source(source, cfg, out) == []


def test_override_wins_over_a_rule(tmp_path):
    export = load_easychair_data(combined_track_export(tmp_path), fixture_config(overrides={12: "Full Paper"}))
    assert types(export)[12] == "Full Paper"


def test_overrides_must_use_known_paper_types():
    with pytest.raises(ValidationError, match="paper_type_overrides"):
        fixture_config(overrides={10: "Panel"})


def test_override_keys_from_json_become_submission_numbers(tmp_path):
    data = {**json.loads(CONFIG_2027.read_text(encoding="utf-8")), "paper_type_overrides": {"10": "Workshop"}}
    (tmp_path / "config.json").write_text(json.dumps(data), encoding="utf-8")
    assert ConferenceConfig.from_json(tmp_path / "config.json").paper_type_overrides == {10: "Workshop"}


# --- ACM article types --------------------------------------------------------

def test_paper_types_need_an_acm_article_type():
    data = json.loads(CONFIG_2027.read_text(encoding="utf-8"))
    data["paper_types"][0]["acm_type"] = "Full Paper"  # the proceedings name, not ACM's
    with pytest.raises(ValidationError, match="not an ACM article type"):
        ConferenceConfig.model_validate(data)


def test_export_writes_the_acm_type_and_keeps_the_section(tmp_path):
    source = combined_track_export(tmp_path)
    export = load_easychair_data(source, fixture_config(overrides={10: "Workshop", 11: "Tutorial"}))
    assert {p.paper_type: p.acm_type for p in papers(export).values()} == {
        "Workshop": "extended abstract", "Tutorial": "tutorial", "Short Paper": "short paper"}
    out = tmp_path / "out.xml"
    export_to_xml(export, str(out))
    import xml.etree.ElementTree as ET
    root = ET.parse(out).getroot()
    assert {(p.findtext("section"), p.findtext("paper_type")) for p in root.findall("paper")} == {
        ("Workshops", "extended abstract"), ("Tutorials", "tutorial"), ("Short Papers", "short paper")}


def test_loader_reports_shared_emails_and_names_not_in_mixed_case(tmp_path):
    source = write_export(tmp_path, [
        {"#": 12, "Track name": "Short", "Title": "P", "Authors": "Ann Lee, BO CHEN", "Decision": "accept"},
    ], [author_row(12), author_row(12, first="BO", last="CHEN", email="ANN@x.org", corresponding=False)])
    export = load_easychair_data(source, fixture_config(overrides={}))
    assert [i.author_name for i in issues(export, "duplicate_author_email")] == ["BO CHEN"]
    assert [i.author_name for i in issues(export, "name_not_mixed_case")] == ["BO CHEN"]


def test_loader_reports_how_the_contact_author_was_chosen(tmp_path):
    source = write_export(tmp_path, [
        {"#": sid, "Track name": "Short", "Title": f"P{sid}", "Authors": "Ann Lee, Bo Chen", "Decision": "accept"}
        for sid in (1, 2, 3)
    ], [
        author_row(1), author_row(1, first="Bo", last="Chen", email="bo@x.org"),                    # both marked
        author_row(2, email="", corresponding=False), author_row(2, first="Bo", last="Chen", email="bo@x.org",
                                                                 corresponding=False),       # nobody marked
        author_row(3, email=""), author_row(3, first="Bo", last="Chen", email=""),            # no emails
    ])
    export = load_easychair_data(source, fixture_config(overrides={}))
    assert {sid: p.contact_author.last_name for sid, p in papers(export).items()} == {1: "Lee", 2: "Chen", 3: "Lee"}
    assert [i.paper_id for i in issues(export, "multiple_corresponding")] == [1, 3]
    assert [i.paper_id for i in issues(export, "contact_author_priority_2")] == [2]
    assert [i.paper_id for i in issues(export, "contact_author_priority_3")] == [3]



# --- ACM Open -----------------------------------------------------------------

def test_loader_prefers_and_checks_acm_open_contact_authors(tmp_path):
    from toolkit import AcmOpenMembers

    def row(sid, last, affiliation, corresponding):
        return {**author_row(sid, first="Ann", last=last, email=f"{last.lower()}@x.org", corresponding=corresponding),
                "Affiliation": affiliation}

    source = write_export(tmp_path, [
        {"#": sid, "Track name": "Short", "Title": f"P{sid}", "Authors": authors, "Decision": "accept"}
        for sid, authors in [(1, "Ann Lee, Ann Kim"), (2, "Ann Lee, Ann Kim"), (3, "Ann Lee, Ann Kim")]
    ], [
        row(1, "Lee", "Other University", True), row(1, "Kim", "Member University", True),   # 2nd marked is a member
        row(2, "Lee", "Other University", True), row(2, "Kim", "Member University", False),  # co-author is a member
        row(3, "Lee", "Other University", True), row(3, "Kim", "Third University", False),   # nobody is a member
    ])
    members = AcmOpenMembers({"Testland": ["Member University"]})
    export = load_easychair_data(source, fixture_config(overrides={}), acm_open_members=members)
    contacts = {sid: p.corresponding_authors[0].last_name for sid, p in papers(export).items()}
    assert contacts == {1: "Kim", 2: "Lee", 3: "Lee"}
    assert [i.paper_id for i in issues(export, "contact_not_acm_open")] == [2]
    assert [i.paper_id for i in issues(export, "no_acm_open_author")] == [3]
    assert "(ACM Open: Member University)" in issues(export, "multiple_corresponding")[0].message

    # A demonstration is not APC-eligible: no ACM Open warning
    demo = write_export(tmp_path / "demo", [
        {"#": 4, "Track name": "Short", "Title": "D", "Authors": "Ann Lee", "Decision": "accept"}],
        [row(4, "Lee", "Other University", True)])
    export = load_easychair_data(demo, fixture_config(overrides={4: "Demonstration Paper"}), acm_open_members=members)
    assert papers(export)[4].acm_type == "demonstration"
    assert not issues(export, "contact_not_acm_open") and not issues(export, "no_acm_open_author")

    # A member contact author with a personal email: ACM cannot match it to the institution
    gmail = write_export(tmp_path / "gmail", [
        {"#": 5, "Track name": "Short", "Title": "G", "Authors": "Ann Lee", "Decision": "accept"}],
        [{**row(5, "Lee", "Member University", True), "Email": "ann.lee@gmail.com"}])
    export = load_easychair_data(gmail, fixture_config(overrides={}), acm_open_members=members)
    assert [i.paper_id for i in issues(export, "contact_personal_email")] == [5]
    assert not issues(export, "contact_not_acm_open") and not issues(export, "no_acm_open_author")

    # Without a member list the loader behaves as before
    export = load_easychair_data(source, fixture_config(overrides={}))
    assert papers(export)[1].corresponding_authors[0].last_name == "Lee"
    assert not issues(export, "contact_not_acm_open") and not issues(export, "no_acm_open_author")


def test_a_warning_if_the_export_does_not_show_who_submitted_the_papers(tmp_path):

    def warnings(files, fmt="xlsx"):
        source = write_export(tmp_path, [{"#": 1, "Track name": "Short", "Title": "P", "Authors": "x", "Decision": "accept"}],
                              [{**author_row(1), "Person #": 11}], fmt=fmt, files=files)
        export = load_easychair_data(source, fixture_config(overrides={}))
        return [i.severity for i in issues(export, "submitters_unknown")]

    assert warnings(None) == ["warning"]                                                      # no such sheet
    assert warnings([{"Submission #": 1, "Version": 1, "Uploaded by": 11}]) == ["warning"]    # without its columns
    assert warnings([{"Submission #": 1, "Version": 1, "Author #": 11}]) == []
    assert warnings(None, "csv") == ["warning"]
    assert warnings([{"Submission #": 1, "Version": 1, "Author #": 11}], "csv") == []


def test_csv_files_give_the_same_submitters_and_deleted_submissions_as_the_workbook(tmp_path):
    from toolkit.easychair.read import drop_deleted, read_easychair
    submissions = [{"#": n, "Track name": "Short", "Title": "P", "Authors": "x", "Decision": "accept",
                    "deleted?": "✔" if n == 3 else ""} for n in (1, 2, 3)]
    authors = [{**author_row(n), "Person #": 10 + n} for n in (1, 2, 3)]
    files = [{"Submission #": 1, "Version": 2, "Author #": 99}, {"Submission #": 1, "Version": 1, "Author #": 11},
             {"Submission #": 2, "Version": 1, "Author #": 12}]
    for fmt in ("xlsx", "csv"):
        read, _ = read_easychair(write_export(tmp_path / fmt, submissions, authors, fmt=fmt, files=files))
        kept, deleted = drop_deleted(read)
        assert (kept["Submitter #"].tolist(), deleted) == ([11, 12], 1), fmt
