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
